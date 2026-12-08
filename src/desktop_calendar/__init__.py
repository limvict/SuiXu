from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("suixu-calendar")
except PackageNotFoundError:
    try:
        __version__ = version("desktop-calendar")
    except PackageNotFoundError:
        __version__ = "0.0.0"
