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
