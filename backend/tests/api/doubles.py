"""Stand-in handlers so router tests can dispatch without Part 4 modules."""

from services.responses import ok


def create_group(ctx):
    return ok({"created": True, "sub": ctx.sub}, status=201)


def explode(ctx):
    raise RuntimeError("invite K7M2Q9XW4B wishlist chocolate assignment pair secret-body")
