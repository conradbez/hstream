"""Web Awesome components in an HStream app: `hstream run showcase.py`."""

from hstream import hs, wa

hs.markdown("# Web Awesome in HStream")

with wa.card(appearance="filled"):
    name = wa.input("Your name", placeholder="Ada", key="name")
    shout = wa.switch("Shout", key="shout")
    greeting = f"Hello, {name or 'stranger'}!"
    wa.callout(greeting.upper() if shout else greeting, variant="brand")

pet = wa.select("Favourite pet", ["Cat", "Dog", "Fish"], "Dog", key="pet")
size = wa.radio_group(
    "Size", ["S", "M", "L"], "M", key="size", orientation="horizontal"
)
volume = wa.slider("Volume", min=0, max=11, key="volume", with_tooltip=True)
low, high = wa.slider("Price range", range=True, min=0, max=100, key="price")
stars = wa.rating("Rating", 3, key="stars")
tags = wa.tag_input("Tags", ["htmx"], key="tags")
agree = wa.checkbox("I agree", key="agree")
toppings = wa.select(
    "Toppings", ["Olives", "Peppers", "Onions"], key="toppings", multiple=True
)
action = wa.menu("Actions", ["Copy", "Share"], key="menu")
clicked = wa.button("Click me", variant="brand", key="click")

with wa.details(summary="Current values"):
    hs.markdown(
        f"pet={pet} size={size} volume={volume} price={low}-{high} stars={stars} "
        f"tags={tags} agree={agree} toppings={toppings} action={action} "
        f"clicked={clicked}"
    )

with wa.tab_group():
    wa.tab("General", panel="general", slot="nav")
    wa.tab("Advanced", panel="advanced", slot="nav")
    wa.tab_panel("General settings live here.", name="general")
    wa.tab_panel("Advanced settings live here.", name="advanced")

# A dialog the browser opens and closes; the input inside still posts.
wa.raw.button("Settings", data_dialog="open settings")
with wa.dialog(id="settings", label="Settings"):
    nickname = wa.input("Nickname", key="nickname")
    hs.markdown(f"nickname={nickname}")
    wa.raw.button("Close", slot="footer", data_dialog="close")

# A stepper: Back/Continue are Web Awesome's own data-stepper buttons, so the
# browser moves the step and posts it; the script renders that step's content.
hs.markdown("## Checkout")
STEPS = {"cart": "Cart", "shipping": "Shipping", "payment": "Payment"}
step = wa.stepper(STEPS, key="checkout", clickable=True, label="Checkout")
stepper_id = "container_for_checkout"

with wa.card():
    if step == "cart":
        quantity = wa.number_input("Quantity", 1, key="quantity", min=1)
        wa.callout(f"{quantity} × HStream sticker", variant="neutral")
    elif step == "shipping":
        address = wa.input("Address", key="address", placeholder="1 Main St")
    else:
        method = wa.radio_group("Pay with", ["Card", "PayPal"], "Card", key="pay")
        wa.callout(f"Paying by {method}. That's it!", variant="success")

    # The buttons are buttons the browser handles alone (no session state).
    with hs.html("div", style="display: flex; gap: 0.5rem; margin-top: 1rem"):
        if step != "cart":
            wa.raw.button("Back", data_stepper=f"previous {stepper_id}")
        if step != "payment":
            needs_address = step == "shipping" and not hs.component_value(key="address")
            wa.raw.button(
                "Continue",
                variant="brand",
                data_stepper=f"next {stepper_id}",
                disabled=needs_address,
            )

# A split panel: drag the divider; its position stays put across reruns
# (the browser owns it), while the script fills both sides.
hs.markdown("## Split panel")
PLANETS = {
    "Mercury": "0.39 AU, 88 days",
    "Earth": "1 AU, 365 days",
    "Mars": "1.52 AU, 687 days",
}
with wa.split_panel(position=30, snap="30% 50%", style="height: 12rem"):
    with hs.html("div", slot="start", style="padding: 1rem; overflow: auto"):
        planet = wa.radio_group("Planet", list(PLANETS), "Earth", key="planet")
    with hs.html("div", slot="end", style="padding: 1rem; overflow: auto"):
        hs.markdown(f"### {planet}\nDistance from the Sun and year: {PLANETS[planet]}.")
