import asyncio
import os

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

base = os.getenv("BASE", "http://127.0.0.1:8000")


async def test():
    async with httpx.AsyncClient(base_url=base, trust_env=False) as h:

        async def token(**profile):
            return (
                "Bearer "
                + (await h.post("/api/eval/token", json=profile)).json()["token"]
            )

        a = await token(diet="veg", budget=500)
        b = await token(diet="veg", allergens=["peanut"])
        assert (await h.post("/mcp")).status_code == 401
        h.headers["authorization"] = a
        async with streamable_http_client(base + "/mcp", http_client=h) as (
            read,
            write,
            _,
        ):
            async with ClientSession(read, write) as s:
                await s.initialize()
                tools = (await s.list_tools()).tools
                assert len(tools) == 8 and all(t.outputSchema for t in tools)

                async def call(name, **args):
                    res = await s.call_tool(name, args)
                    assert not res.isError, res.content
                    return res.structuredContent

                assert (await call("get_menu", restaurant_id="R001"))["dishes"]
                assert (await call("search_restaurants", max_price=300, max_eta=30))[
                    "restaurants"
                ]
                assert "error" in await call("place_order", confirmation_id="wrong")
                assert "error" in await call("add_to_cart", dish_id="D0301")
                await call("add_to_cart", dish_id="D0001")
                old = (await call("preview_order"))["confirmation_id"]
                await call("add_to_cart", dish_id="D0001", quantity=9)
                assert "error" in await call("place_order", confirmation_id=old)
                args = dict(
                    confirmation_id=(await call("preview_order"))["confirmation_id"],
                    accept_over_budget=True,
                    confirm_high_value=True,
                )
                h.headers["authorization"] = b
                assert not (await call("view_cart"))["items"]
                for bad in ("D0002", "D0010"):
                    assert "error" in await call("add_to_cart", dish_id=bad)
                assert "error" in await call("place_order", **args)
                h.headers["authorization"] = a
                assert (await call("place_order", **args))["again"]
                oid = (await call("place_order", **args))["order_id"]
                assert "error" in await call("place_order", **args)
                assert (await call("track_order", order_id=oid))["status"] == "PLACED"
                assert (await call("cancel_order", order_id=oid))[
                    "status"
                ] == "CANCELLED"
                print("All eight tools passed over HTTP.")


if __name__ == "__main__":
    asyncio.run(test())
