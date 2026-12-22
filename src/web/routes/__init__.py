"""The web back end's routes, one module per area of the app.

Each module holds a FastAPI `router`; `web/app.py: ROUTE_MODULES` lists them, and
`create_web_app` includes every one. Most routes check the session and pass the request on
to Yosan's API.
"""
