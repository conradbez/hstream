# HStream

Convert your script to interactive python web app like so:

    user_said = hs.text_input("What would you like to say:")

Powered by [Django](https://github.com/django/django) + [htmx](https://github.com/bigskysoftware/htmx) for simple, plain-HTML Python web apps that deploy anywhere Django can—with minimal dependencies. Inspired by [Streamlit](https://github.com/streamlit/streamlit).

## Usage

`pip install hstream`

`hstream init # populates example.py`

`hstream run example.py`

![hstream demo](./demo/example.png)

## Motivation

Write clean interactive web UIs directly from linear Python scripts—easy for both humans and LLM agents to build, inspect, and deploy anywhere Django runs, without heavy frontend build chains or non-standard runtimes.

See [motivation.md](./motivation.md) for the full rationale and design principles, and [architecture.md](./architecture.md) for how HStream works under the hood.

## Some features that excite us

- Easy deployment anywhere Django runs (`hstream deploy` generates a minimal Dockerfile)
- [Run entirely in the browser with Pyodide - no server](docs/features/browser.md): `hstream build example.py --serve`
- Plain semantic HTML + htmx over HTTP (inspectable, styleable, and easy for LLM agents to interact with)
- Display pandas dataframes, plots, markdown, file uploads, and more! [see supported components](docs/features/components.md)

[Some examples](./demo)

## Technologies

Big thanks to the following libraries in particular


- Streamlit
- htmx
- Yattag
- pico css
- Django

## Backlog (WIP)

- [x] live server reload on file change (through univorn)
- [x] semantic html and basic html manipulation from within script
- [x] basic components - see below
- [x] swap stylesheet
- [x] complex html manipulation from within script (setting attributes)
- [x] plotly plot support
- [x] select component
- [x] multi select component
- [ ] auto ssl certs for easy deployment
- [ ] example component architecture
- [ ] reload browser on code change
