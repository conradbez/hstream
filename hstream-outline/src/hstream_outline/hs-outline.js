// Built from hstream-outline/frontend (npm run build). Do not edit.
import{LitElement as W,css as X,html as F,nothing as Y}from"https://cdn.jsdelivr.net/npm/lit@3.3.3/+esm";import{repeat as Z}from"https://cdn.jsdelivr.net/npm/lit@3.3.3/directives/repeat.js/+esm";import{live as G}from"https://cdn.jsdelivr.net/npm/lit@3.3.3/directives/live.js/+esm";import{unsafeHTML as tt}from"https://cdn.jsdelivr.net/npm/lit@3.3.3/directives/unsafe-html.js/+esm";import{Marked as et}from"https://cdn.jsdelivr.net/npm/marked@15.0.12/lib/marked.esm.js";var K=0;function N(){return K+=1,`b${Date.now().toString(36)}${K.toString(36)}${Math.random().toString(36).slice(2,6)}`}function m(r,n=""){return{id:N(),parentId:r,title:n,text:"",collapsed:!1,children:[]}}function p(r){let n={};for(let[t,e]of Object.entries(r.bullets))n[t]={...e,children:[...e.children]};return{bullets:n,rootIds:[...r.rootIds]}}function g(r,n){let t=r.bullets[n].parentId,e=t?r.bullets[t].children:r.rootIds;return{list:e,index:e.indexOf(n),parentId:t}}function u(r,n,t){n?r.bullets[n]={...r.bullets[n],children:t}:r.rootIds=t}function w(r){let n={bullets:{},rootIds:[]},t=(e,l)=>{let s=typeof e.id=="string"&&e.id&&!n.bullets[e.id]?e.id:N(),i={id:s,parentId:l,title:String(e.title??""),text:String(e.text??""),collapsed:!!e.collapsed,children:[]};return n.bullets[s]=i,i.children=(Array.isArray(e.children)?e.children:[]).map(o=>t(o,s)),s};if(n.rootIds=(Array.isArray(r)?r:[]).map(e=>t(e,null)),n.rootIds.length===0){let e=m(null);n.bullets[e.id]=e,n.rootIds=[e.id]}return n}function S(r){let n=t=>{let e=r.bullets[t];return{id:e.id,title:e.title,text:e.text,collapsed:e.collapsed,children:e.children.map(n)}};return r.rootIds.map(n)}function v(r){let n=t=>({id:String(t?.id??""),title:String(t?.title??""),text:String(t?.text??""),collapsed:!!t?.collapsed,children:Array.isArray(t?.children)?t.children.map(n):[]});return JSON.stringify(Array.isArray(r)?r.map(n):[])}function E(r){let n=[],t=(e,l)=>{for(let s of e){n.push({id:s,depth:l});let i=r.bullets[s];i.collapsed||t(i.children,l+1)}};return t(r.rootIds,0),n}function M(r){return E(r).flatMap(({id:n})=>[{id:n,field:"title"},{id:n,field:"body"}])}function I(r,n,t){let e=M(r),l=e.findIndex(i=>i.id===n.id&&i.field===(n.field??"title")),s=e[l+t];return s?{...s,caret:t===1?"start":"end"}:null}function R(r,n,t){let e=t.replace(/\s*\n\s*/g," ");if(r.bullets[n].title===e)return r;let l=p(r);return l.bullets[n].title=e,l}function k(r,n,t){if(r.bullets[n].text===t)return r;let e=p(r);return e.bullets[n].text=t,e}function $(r,n){let t=p(r);return t.bullets[n].collapsed=!t.bullets[n].collapsed,t}function A(r,n){let t=p(r),{list:e,index:l,parentId:s}=g(t,n),i=m(s);t.bullets[i.id]=i;let o=[...e];return o.splice(l+1,0,i.id),u(t,s,o),{state:t,focus:{id:i.id,field:"title",caret:"end"}}}function B(r,n,t){let e=p(r),{list:l,index:s,parentId:i}=g(e,n),o=m(i);e.bullets[o.id]=o;let a=[...l];return a.splice(s,0,o.id),u(e,i,a),{state:e,focus:{id:n,field:t,caret:"start"}}}function C(r,n){let t=p(r),{list:e,index:l,parentId:s}=g(t,n),i=m(s);i.children=[n],t.bullets[i.id]=i,t.bullets[n].parentId=i.id;let o=[...e];return o.splice(l,1,i.id),u(t,s,o),{state:t,focus:{id:i.id,field:"title",caret:"end"}}}function H(r,n,t){let e=p(r),l=e.bullets[n],{list:s,index:i,parentId:o}=g(e,n),a=m(o,l.title.slice(t).trimStart());l.title=l.title.slice(0,t).trimEnd(),e.bullets[a.id]=a;let c=[...s];return c.splice(i+1,0,a.id),u(e,o,c),{state:e,focus:{id:a.id,field:"title",caret:"start"}}}function O(r,n,t){let{list:e,index:l}=g(r,n);if(l<=0)return{state:r};let s=p(r),i=e[l-1],o=s.bullets[n];return u(s,o.parentId,e.filter(a=>a!==n)),s.bullets[i]={...s.bullets[i],collapsed:!1,children:[...s.bullets[i].children,n]},o.parentId=i,{state:s,focus:{id:n,field:t}}}function U(r,n,t){let e=r.bullets[n];if(!e.parentId)return{state:r};let l=p(r),s=l.bullets[e.parentId],i=s.parentId;u(l,s.id,s.children.filter(c=>c!==n));let o=i?l.bullets[i].children:l.rootIds,a=[...o];return a.splice(o.indexOf(s.id)+1,0,n),u(l,i,a),l.bullets[n].parentId=i,{state:l,focus:{id:n,field:t}}}function P(r,n,t){let e=p(r),{list:l,index:s,parentId:i}=g(e,n);if(s>0){let o=[...l];[o[s-1],o[s]]=[o[s],o[s-1]],u(e,i,o)}else if(i){let a=e.bullets[i].parentId;u(e,i,l.filter(b=>b!==n));let c=a?e.bullets[a].children:e.rootIds,d=[...c];d.splice(c.indexOf(i),0,n),u(e,a,d),e.bullets[n].parentId=a}else return{state:r};return{state:e,focus:{id:n,field:t}}}function q(r,n,t){let e=p(r),{list:l,index:s,parentId:i}=g(e,n);if(s<l.length-1){let o=[...l];[o[s+1],o[s]]=[o[s],o[s+1]],u(e,i,o)}else if(i){let a=e.bullets[i].parentId;u(e,i,l.filter(b=>b!==n));let c=a?e.bullets[a].children:e.rootIds,d=[...c];d.splice(c.indexOf(i)+1,0,n),u(e,a,d),e.bullets[n].parentId=a}else return{state:r};return{state:e,focus:{id:n,field:t}}}function z(r,n){let t=r.bullets[n];if(t.children.length>0)return{state:r};if(r.rootIds.length===1&&r.rootIds[0]===n)return{state:r};let e=M(r),l=e.findIndex(a=>a.id===n&&a.field==="title"),s=l>0?e[l-1]:e[l+2]??null,i=p(r),{list:o}=g(i,n);return u(i,t.parentId,o.filter(a=>a!==n)),delete i.bullets[n],{state:i,focus:s?{...s,caret:l>0?"end":"start"}:null}}function j(r,n,t,e,l){let s=t.split(/\r?\n/).map(h=>({depth:(h.match(/^[ \t]*/)?.[0]??"").replace(/\t/g,"    ").length,title:h.replace(/^\s*(?:[•\-–—*]\s+)?/,"").trim()})).filter(h=>h.title!=="");if(s.length===0)return{state:r};let i=p(r),[o,...a]=s,c=i.bullets[n];c.title=c.title.slice(0,e)+o.title+c.title.slice(l);let d=[{depth:o.depth,id:n}],b=n;for(let h of a){for(;d.length>1&&d[d.length-1].depth>h.depth;)d.pop();let x=d[d.length-1],f;if(h.depth>x.depth){let T=i.bullets[x.id];f=m(x.id,h.title),i.bullets[f.id]=f,i.bullets[x.id]={...T,collapsed:!1,children:[f.id,...T.children]},d.push({depth:h.depth,id:f.id})}else{let{list:T,index:_,parentId:L}=g(i,x.id);f=m(L,h.title),i.bullets[f.id]=f;let D=[...T];D.splice(_+1,0,f.id),u(i,L,D),d[d.length-1]={depth:Math.max(h.depth,x.depth),id:f.id}}b=f.id}return{state:i,focus:{id:b,field:"title",caret:"end"}}}var nt=24,rt=400,it=r=>r.replace(/[&<>"']/g,n=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[n]),V=new et({gfm:!0,breaks:!0});V.use({renderer:{html:({text:r})=>it(r)}});function J(r){return r.selectionStart===0&&r.selectionEnd===0}function lt(r){return!r.value.slice(0,r.selectionStart).includes(`
`)}function st(r){return!r.value.slice(r.selectionEnd).includes(`
`)}var y=class extends W{constructor(){super(...arguments);this.value="[]";this.placeholder="Untitled";this.readonly=!1;this.tree=w([]);this.editing=null;this.pendingFocus=null;this.sent=[];this.onFocusOut=t=>{let e=t.relatedTarget;e&&(this.contains(e)||this.shadowRoot?.contains(e))||(this.editing=null,this.flush())}}willUpdate(t){if(!t.has("value"))return;let e;try{e=JSON.parse(this.value||"[]")}catch{return}let l=v(e);this.sent.includes(l)||l===v(S(this.tree))||(this.tree=w(e))}commit(t,e){e&&(this.pendingFocus=e,this.requestUpdate()),t!==this.tree&&(this.tree=t,window.clearTimeout(this.timer),this.timer=window.setTimeout(()=>this.flush(),rt))}apply(t,e){t.focus&&t.focus.caret===void 0&&e&&(t.focus.caret=e.selectionStart),this.commit(t.state,t.focus??null)}flush(){window.clearTimeout(this.timer),this.timer=void 0;let t=v(S(this.tree));t!==this.sent[this.sent.length-1]&&(t===v(ot(this.value))&&this.sent.length===0||(this.sent=[...this.sent.slice(-19),t],this.dispatchEvent(new CustomEvent("hs-change",{detail:t,bubbles:!0,composed:!0}))))}connectedCallback(){super.connectedCallback(),this.addEventListener("focusout",this.onFocusOut)}disconnectedCallback(){this.removeEventListener("focusout",this.onFocusOut),this.timer!==void 0&&this.flush(),super.disconnectedCallback()}editor(t,e){return this.renderRoot.querySelector(`textarea[data-id="${CSS.escape(t)}"][data-field="${e}"]`)}updated(){for(let i of this.renderRoot.querySelectorAll("textarea"))i.style.height="auto",i.style.height=`${i.scrollHeight+i.offsetHeight-i.clientHeight}px`;let t=this.pendingFocus;if(!t)return;let e=t.field??"title";if(e==="body"&&(this.editing?.id!==t.id||this.editing.field!=="body")){this.editing={id:t.id,field:e};return}this.pendingFocus=null;let l=this.editor(t.id,e);if(!l)return;l.focus({preventScroll:!1});let s=t.caret==="start"?0:t.caret==="end"||t.caret===void 0?l.value.length:t.caret;l.setSelectionRange(s,s)}structuralKey(t,e,l){let s=t.currentTarget,i=this.tree,o=t.metaKey||t.ctrlKey;if(t.key==="Enter"&&o&&t.shiftKey)return t.preventDefault(),this.apply(C(i,e)),!0;if(t.key==="Tab")return t.preventDefault(),this.apply(t.shiftKey?U(i,e,l):O(i,e,l),s),!0;if(t.altKey&&t.shiftKey&&(t.key==="ArrowUp"||t.key==="ArrowDown"))return t.preventDefault(),this.apply(t.key==="ArrowUp"?P(i,e,l):q(i,e,l),s),!0;if(t.shiftKey||t.altKey||o)return!1;if(t.key==="ArrowUp"&&lt(s)){let a=I(i,{id:e,field:l},-1);return a&&(t.preventDefault(),this.commit(this.tree,a)),!0}if(t.key==="ArrowDown"&&st(s)){let a=I(i,{id:e,field:l},1);return a&&(t.preventDefault(),this.commit(this.tree,a)),!0}return!1}onTitleKeyDown(t,e){if(this.structuralKey(t,e,"title"))return;let l=t.currentTarget,s=this.tree.bullets[e];if(t.key==="Enter"&&t.shiftKey){t.preventDefault(),this.commit(this.tree,{id:e,field:"body",caret:"start"});return}if(t.key==="Enter"){t.preventDefault();let i=l.selectionStart;s.title!==""&&i===0&&l.selectionEnd===0?this.apply(B(this.tree,e,"title")):i<s.title.length?this.apply(H(this.tree,e,i)):s.text!==""?this.commit(this.tree,{id:e,field:"body",caret:"start"}):this.apply(A(this.tree,e));return}t.key==="Backspace"&&J(l)&&s.title===""&&s.text===""&&s.children.length===0&&(t.preventDefault(),this.apply(z(this.tree,e)))}onBodyKeyDown(t,e){if(this.structuralKey(t,e,"body"))return;let l=t.currentTarget,s=this.tree.bullets[e];if(t.key==="Enter"&&!t.shiftKey&&(t.metaKey||t.ctrlKey||l.value==="")){t.preventDefault();let i=k(this.tree,e,l.value.replace(/\s+$/,""));this.apply(A(i,e));return}if(t.key==="Escape"){t.preventDefault(),this.commit(this.tree,{id:e,field:"title",caret:"end"});return}t.key==="Backspace"&&J(l)&&s.text===""&&(t.preventDefault(),this.commit(this.tree,{id:e,field:"title",caret:"end"}))}onTitlePaste(t,e){let l=t.clipboardData?.getData("text/plain")??"";if(!l.includes(`
`))return;t.preventDefault();let s=t.currentTarget;this.apply(j(this.tree,e,l,s.selectionStart,s.selectionEnd))}renderRow(t,e){let l=this.tree.bullets[t],s=l.children.length>0,i=this.editing?.id===t&&this.editing.field==="body",o=l.text!==""||i,a=this.readonly;return F`
      <div class="row" style="margin-left:${e*nt}px" data-row=${t}>
        <div class="gutter">
          <button
            class="caret ${s?"":"caret--hidden"}"
            tabindex="-1"
            aria-label=${l.collapsed?"Expand":"Collapse"}
            @click=${()=>this.commit($(this.tree,t))}
          >${l.collapsed?"\u25B8":"\u25BE"}</button>
          <button
            class="dot ${s&&l.collapsed?"dot--full":""}"
            tabindex="-1"
            aria-label=${s?l.collapsed?"Expand":"Collapse":"Edit"}
            @click=${()=>s?this.commit($(this.tree,t)):this.commit(this.tree,{id:t,field:"title",caret:"end"})}
          ></button>
        </div>
        <div class="fields">
          <textarea
            class="text title"
            rows="1"
            spellcheck="false"
            data-id=${t}
            data-field="title"
            placeholder=${this.placeholder}
            ?readonly=${a}
            .value=${G(l.title)}
            @input=${c=>this.commit(R(this.tree,t,c.target.value))}
            @keydown=${c=>!a&&this.onTitleKeyDown(c,t)}
            @paste=${c=>!a&&this.onTitlePaste(c,t)}
            @focus=${()=>this.editing={id:t,field:"title"}}
          ></textarea>
          ${o?F`<div class="view ${i?"view--editing":""}">
                <div
                  class="md"
                  @mousedown=${c=>{c.target.closest("a")||a||(c.preventDefault(),this.commit(this.tree,{id:t,field:"body",caret:"end"}))}}
                >${tt(V.parse(l.text))}</div>
                <textarea
                  class="text body"
                  rows="1"
                  spellcheck="false"
                  data-id=${t}
                  data-field="body"
                  placeholder="Notes (markdown). ⌘/Ctrl+Enter: next bullet. Esc: back to the title."
                  ?readonly=${a}
                  .value=${G(l.text)}
                  @input=${c=>this.commit(k(this.tree,t,c.target.value))}
                  @keydown=${c=>!a&&this.onBodyKeyDown(c,t)}
                  @focus=${()=>this.editing={id:t,field:"body"}}
                  @blur=${()=>{this.editing?.id===t&&this.editing.field==="body"&&(this.editing=null)}}
                ></textarea>
              </div>`:Y}
        </div>
      </div>
    `}render(){let t=E(this.tree);return F`<div class="root" role="tree">
      ${Z(t,e=>e.id,e=>this.renderRow(e.id,e.depth))}
    </div>`}};y.properties={value:{},placeholder:{},readonly:{type:Boolean,reflect:!0},tree:{state:!0},editing:{state:!0}},y.styles=X`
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
  `;function ot(r){try{return JSON.parse(r||"[]")}catch{return[]}}customElements.get("hs-outline")||customElements.define("hs-outline",y);export{y as HsOutline};
