/**
 * <hs-outline>: a Workflowy-style outliner, ported from dot-dash's BulletRow
 * (prompt-build-tool-dnd/src/outline/BulletRow.tsx).
 *
 * Each bullet has a one-line title and a markdown body. The body shows as
 * rendered markdown until you click into it. Keys:
 *
 *   Enter              title: new bullet / split / go to notes;
 *                      notes: newline (in empty notes: new bullet)
 *   Mod+Enter          notes: new bullet
 *   Shift+Enter        title: go to notes; notes: newline
 *   Escape             notes: back to the title
 *   Mod+Shift+Enter    wrap this bullet in a new parent
 *   Tab / Shift+Tab    indent / outdent
 *   Alt+Shift+Up/Down  move the bullet
 *   Up / Down          previous / next line, across bullets
 *   Backspace          on an empty bullet: delete it
 *
 * hstream contract: the server renders `value` (the tree as JSON) and an
 * `hx-trigger="hs-change"`. Edits fire `hs-change` with the new JSON as
 * `detail`, debounced and flushed when focus leaves the outline. When the
 * response morphs `value` back in, a value this element sent is ignored (you
 * may have typed since); any other value replaces the tree (the script set it).
 *
 * Everything renders in a shadow root, so htmx morphs never touch it; the
 * light-DOM list the server renders (for agents and no-JS clients) stays
 * hidden because the shadow root has no <slot>.
 */
// build.mjs maps 'lit' and its directives to pinned jsdelivr ESM URLs.
import { LitElement, css, html, nothing, type PropertyValues } from 'lit';
import { repeat } from 'lit/directives/repeat.js';
import { live } from 'lit/directives/live.js';
import { unsafeHTML } from 'lit/directives/unsafe-html.js';
import { Marked } from 'marked';
import * as T from './tree';

const INDENT = 24; // px per level
const DEBOUNCE_MS = 400;

const escapeHtml = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);

// Raw HTML in a body is shown as text: the value can come from anywhere.
const md = new Marked({ gfm: true, breaks: true });
md.use({ renderer: { html: ({ text }) => escapeHtml(text) } });

function caretAtStart(el: HTMLTextAreaElement) {
  return el.selectionStart === 0 && el.selectionEnd === 0;
}
function caretOnFirstLine(el: HTMLTextAreaElement) {
  return !el.value.slice(0, el.selectionStart).includes('\n');
}
function caretOnLastLine(el: HTMLTextAreaElement) {
  return !el.value.slice(el.selectionEnd).includes('\n');
}

export class HsOutline extends LitElement {
  static properties = {
    value: {},
    placeholder: {},
    readonly: { type: Boolean, reflect: true },
    tree: { state: true },
    editing: { state: true },
  };

  /** The tree as JSON (a list of {id, title, text, collapsed, children}). */
  value = '[]';
  placeholder = 'Untitled';
  readonly = false;

  private tree: T.State = T.fromNodes([]);
  /** The editor the caret is in, for the body's read/edit swap. */
  private editing: { id: string; field: T.Field } | null = null;

  private pendingFocus: T.Focus | null = null;
  private sent: string[] = [];
  private timer: number | undefined;

  // ---- value in / value out -------------------------------------------------

  protected willUpdate(changed: PropertyValues<this>) {
    if (!changed.has('value')) return;
    let parsed: unknown;
    try {
      parsed = JSON.parse(this.value || '[]');
    } catch {
      return;
    }
    const incoming = T.canonical(parsed);
    // Our own value echoed back by the server: keep the live tree.
    if (this.sent.includes(incoming) || incoming === T.canonical(T.toNodes(this.tree))) return;
    this.tree = T.fromNodes(parsed as T.Node[]);
  }

  private commit(next: T.State, focus?: T.Focus | null) {
    if (focus) {
      this.pendingFocus = focus;
      this.requestUpdate();
    }
    if (next === this.tree) return;
    this.tree = next;
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => this.flush(), DEBOUNCE_MS);
  }

  private apply(r: T.Result, el?: HTMLTextAreaElement) {
    // Ops that keep the caret in place (indent, move) return a focus without
    // one: remember where it was, since moving a row can drop the selection.
    if (r.focus && r.focus.caret === undefined && el) r.focus.caret = el.selectionStart;
    this.commit(r.state, r.focus ?? null);
  }

  /** Post now if anything changed since the last post. */
  flush() {
    window.clearTimeout(this.timer);
    this.timer = undefined;
    const json = T.canonical(T.toNodes(this.tree));
    if (json === this.sent[this.sent.length - 1]) return;
    if (json === T.canonical(safeParse(this.value)) && this.sent.length === 0) return;
    this.sent = [...this.sent.slice(-19), json];
    this.dispatchEvent(new CustomEvent('hs-change', { detail: json, bubbles: true, composed: true }));
  }

  connectedCallback() {
    super.connectedCallback();
    this.addEventListener('focusout', this.onFocusOut);
  }

  disconnectedCallback() {
    this.removeEventListener('focusout', this.onFocusOut);
    if (this.timer !== undefined) this.flush();
    super.disconnectedCallback();
  }

  private onFocusOut = (e: FocusEvent) => {
    const to = e.relatedTarget as globalThis.Node | null;
    if (to && (this.contains(to) || this.shadowRoot?.contains(to))) return;
    this.editing = null;
    this.flush();
  };

  // ---- focus & sizing -------------------------------------------------------

  private editor(id: string, field: T.Field) {
    return this.renderRoot.querySelector<HTMLTextAreaElement>(
      `textarea[data-id="${CSS.escape(id)}"][data-field="${field}"]`,
    );
  }

  protected updated() {
    for (const ta of this.renderRoot.querySelectorAll('textarea')) {
      ta.style.height = 'auto';
      // scrollHeight leaves out the border; add it back so nothing clips.
      ta.style.height = `${ta.scrollHeight + ta.offsetHeight - ta.clientHeight}px`;
    }
    const f = this.pendingFocus;
    if (!f) return;
    const field = f.field ?? 'title';
    if (field === 'body' && (this.editing?.id !== f.id || this.editing.field !== 'body')) {
      // The body's editor is hidden until it's being edited: show it first.
      this.editing = { id: f.id, field };
      return; // updated() runs again
    }
    this.pendingFocus = null;
    const el = this.editor(f.id, field);
    if (!el) return;
    el.focus({ preventScroll: false });
    const pos = f.caret === 'start' ? 0 : f.caret === 'end' || f.caret === undefined ? el.value.length : f.caret;
    el.setSelectionRange(pos, pos);
  }

  // ---- keys -----------------------------------------------------------------

  /** Keys that act on the bullet as a whole, the same from title or body. */
  private structuralKey(e: KeyboardEvent, id: string, field: T.Field): boolean {
    const el = e.currentTarget as HTMLTextAreaElement;
    const s = this.tree;
    const mod = e.metaKey || e.ctrlKey;

    if (e.key === 'Enter' && mod && e.shiftKey) {
      e.preventDefault();
      this.apply(T.addParent(s, id));
      return true;
    }
    if (e.key === 'Tab') {
      e.preventDefault();
      this.apply(e.shiftKey ? T.outdent(s, id, field) : T.indent(s, id, field), el);
      return true;
    }
    if (e.altKey && e.shiftKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
      e.preventDefault();
      this.apply(e.key === 'ArrowUp' ? T.moveUp(s, id, field) : T.moveDown(s, id, field), el);
      return true;
    }
    if (e.shiftKey || e.altKey || mod) return false;
    if (e.key === 'ArrowUp' && caretOnFirstLine(el)) {
      const f = T.moveFocus(s, { id, field }, -1);
      if (f) {
        e.preventDefault();
        this.commit(this.tree, f);
      }
      return true;
    }
    if (e.key === 'ArrowDown' && caretOnLastLine(el)) {
      const f = T.moveFocus(s, { id, field }, 1);
      if (f) {
        e.preventDefault();
        this.commit(this.tree, f);
      }
      return true;
    }
    return false;
  }

  private onTitleKeyDown(e: KeyboardEvent, id: string) {
    if (this.structuralKey(e, id, 'title')) return;
    const el = e.currentTarget as HTMLTextAreaElement;
    const b = this.tree.bullets[id];

    if (e.key === 'Enter' && e.shiftKey) {
      e.preventDefault();
      this.commit(this.tree, { id, field: 'body', caret: 'start' });
      return;
    }
    if (e.key === 'Enter') {
      // At the start: room above. Mid-line: split. At the end: a new bullet
      // (Workflowy), or the body when it already has text.
      e.preventDefault();
      const at = el.selectionStart;
      if (b.title !== '' && at === 0 && el.selectionEnd === 0) this.apply(T.addSiblingBefore(this.tree, id, 'title'));
      else if (at < b.title.length) this.apply(T.splitTitle(this.tree, id, at));
      else if (b.text !== '') {
        this.commit(this.tree, { id, field: 'body', caret: 'start' });
      } else this.apply(T.addSiblingAfter(this.tree, id));
      return;
    }
    if (e.key === 'Backspace' && caretAtStart(el) && b.title === '' && b.text === '' && b.children.length === 0) {
      e.preventDefault();
      this.apply(T.deleteBullet(this.tree, id));
    }
  }

  private onBodyKeyDown(e: KeyboardEvent, id: string) {
    if (this.structuralKey(e, id, 'body')) return;
    const el = e.currentTarget as HTMLTextAreaElement;
    const b = this.tree.bullets[id];

    // Notes hold paragraphs, so Enter is a newline (blank lines included).
    // Mod+Enter, or Enter in notes still empty, moves on to a new bullet.
    if (e.key === 'Enter' && !e.shiftKey && ((e.metaKey || e.ctrlKey) || el.value === '')) {
      e.preventDefault();
      const trimmed = T.setText(this.tree, id, el.value.replace(/\s+$/, ''));
      this.apply(T.addSiblingAfter(trimmed, id));
      return;
    }
    if (e.key === 'Escape') {
      e.preventDefault();
      this.commit(this.tree, { id, field: 'title', caret: 'end' });
      return;
    }
    if (e.key === 'Backspace' && caretAtStart(el) && b.text === '') {
      e.preventDefault();
      this.commit(this.tree, { id, field: 'title', caret: 'end' });
    }
  }

  private onTitlePaste(e: ClipboardEvent, id: string) {
    const text = e.clipboardData?.getData('text/plain') ?? '';
    if (!text.includes('\n')) return;
    e.preventDefault();
    const el = e.currentTarget as HTMLTextAreaElement;
    this.apply(T.pasteTitles(this.tree, id, text, el.selectionStart, el.selectionEnd));
  }

  // ---- render ---------------------------------------------------------------

  private renderRow(id: string, depth: number) {
    const b = this.tree.bullets[id];
    const hasChildren = b.children.length > 0;
    const editingBody = this.editing?.id === id && this.editing.field === 'body';
    const showBody = b.text !== '' || editingBody;
    const ro = this.readonly;

    return html`
      <div class="row" style="margin-left:${depth * INDENT}px" data-row=${id}>
        <div class="gutter">
          <button
            class="caret ${hasChildren ? '' : 'caret--hidden'}"
            tabindex="-1"
            aria-label=${b.collapsed ? 'Expand' : 'Collapse'}
            @click=${() => this.commit(T.toggleCollapse(this.tree, id))}
          >${b.collapsed ? '▸' : '▾'}</button>
          <button
            class="dot ${hasChildren && b.collapsed ? 'dot--full' : ''}"
            tabindex="-1"
            aria-label=${hasChildren ? (b.collapsed ? 'Expand' : 'Collapse') : 'Edit'}
            @click=${() =>
              hasChildren
                ? this.commit(T.toggleCollapse(this.tree, id))
                : this.commit(this.tree, { id, field: 'title', caret: 'end' })}
          ></button>
        </div>
        <div class="fields">
          <textarea
            class="text title"
            rows="1"
            spellcheck="false"
            data-id=${id}
            data-field="title"
            placeholder=${this.placeholder}
            ?readonly=${ro}
            .value=${live(b.title)}
            @input=${(e: InputEvent) => this.commit(T.setTitle(this.tree, id, (e.target as HTMLTextAreaElement).value))}
            @keydown=${(e: KeyboardEvent) => !ro && this.onTitleKeyDown(e, id)}
            @paste=${(e: ClipboardEvent) => !ro && this.onTitlePaste(e, id)}
            @focus=${() => (this.editing = { id, field: 'title' })}
          ></textarea>
          ${showBody
            ? html`<div class="view ${editingBody ? 'view--editing' : ''}">
                <div
                  class="md"
                  @mousedown=${(e: MouseEvent) => {
                    if ((e.target as HTMLElement).closest('a') || ro) return;
                    e.preventDefault();
                    this.commit(this.tree, { id, field: 'body', caret: 'end' });
                  }}
                >${unsafeHTML(md.parse(b.text) as string)}</div>
                <textarea
                  class="text body"
                  rows="1"
                  spellcheck="false"
                  data-id=${id}
                  data-field="body"
                  placeholder="Notes (markdown). ⌘/Ctrl+Enter: next bullet. Esc: back to the title."
                  ?readonly=${ro}
                  .value=${live(b.text)}
                  @input=${(e: InputEvent) => this.commit(T.setText(this.tree, id, (e.target as HTMLTextAreaElement).value))}
                  @keydown=${(e: KeyboardEvent) => !ro && this.onBodyKeyDown(e, id)}
                  @focus=${() => (this.editing = { id, field: 'body' })}
                  @blur=${() => {
                    if (this.editing?.id === id && this.editing.field === 'body') this.editing = null;
                  }}
                ></textarea>
              </div>`
            : nothing}
        </div>
      </div>
    `;
  }

  render() {
    const rows = T.flatten(this.tree);
    return html`<div class="root" role="tree">
      ${repeat(rows, (r) => r.id, (r) => this.renderRow(r.id, r.depth))}
    </div>`;
  }

  static styles = css`
    :host {
      display: block;
      margin-block-end: var(--pico-spacing, 1rem);
      color: var(--pico-color, inherit);
      font: inherit;
      --hs-outline-dot: var(--pico-muted-color, #888);
      --hs-outline-accent: var(--pico-primary, #1095c1);
    }
    .row { display: flex; align-items: flex-start; gap: 2px; padding: 1px 0; }
    .gutter { display: flex; align-items: center; height: 1.6em; flex: none; }
    button {
      all: unset; cursor: pointer; display: inline-flex; align-items: center;
      justify-content: center; width: 1.1em; height: 1.6em; color: var(--hs-outline-dot);
    }
    .caret { font-size: 0.75em; opacity: 0; transition: opacity 0.1s; }
    .row:hover .caret { opacity: 1; }
    .caret--hidden { visibility: hidden; }
    .dot::before {
      content: ''; width: 7px; height: 7px; border-radius: 50%;
      background: var(--hs-outline-dot);
    }
    .dot--full::before { box-shadow: 0 0 0 4px color-mix(in srgb, var(--hs-outline-dot) 30%, transparent); }
    .dot:hover::before { background: var(--hs-outline-accent); }
    .fields { flex: 1; min-width: 0; }
    .text {
      all: unset; box-sizing: border-box; display: block; width: 100%;
      resize: none; overflow: hidden; white-space: pre-wrap; overflow-wrap: anywhere;
      line-height: 1.6; font: inherit; color: inherit;
    }
    .text::placeholder { color: var(--hs-outline-dot); opacity: 0.7; }
    .title { font-weight: 600; }
    .view { display: grid; font-size: 0.92em; color: var(--pico-muted-color, inherit); }
    .view > * { grid-area: 1 / 1; }
    .view .body { visibility: hidden; }
    .view--editing .body {
      visibility: visible;
      /* Notes are for paragraphs: a real writing box while editing. */
      min-height: calc(5 * 1.6em + 1.2em);
      padding: 0.6em 0.75em;
      margin: 0.2em 0 0.4em;
      border: 1px solid var(--pico-form-element-border-color, rgba(127, 127, 127, 0.35));
      border-radius: var(--pico-border-radius, 0.25rem);
      background: var(--pico-form-element-background-color, transparent);
      color: var(--pico-color, inherit);
    }
    .view--editing .body:focus {
      border-color: var(--pico-form-element-focus-color, var(--hs-outline-accent));
    }
    .view--editing .md { visibility: hidden; }
    .md { cursor: text; line-height: 1.6; min-height: 1.6em; }
    .md > :first-child { margin-top: 0; }
    .md > :last-child { margin-bottom: 0; }
    .md p, .md ul, .md ol, .md pre, .md blockquote { margin: 0 0 0.4em; }
    .md ul, .md ol { padding-left: 1.2em; }
    .md code { font-size: 0.9em; padding: 0 0.25em; border-radius: 3px;
      background: var(--pico-code-background-color, rgba(127,127,127,0.15)); }
    .md a { color: var(--hs-outline-accent); }
  `;
}

function safeParse(s: string): unknown {
  try {
    return JSON.parse(s || '[]');
  } catch {
    return [];
  }
}

if (!customElements.get('hs-outline')) customElements.define('hs-outline', HsOutline);

declare global {
  interface HTMLElementTagNameMap {
    'hs-outline': HsOutline;
  }
}
