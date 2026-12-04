import asyncio


def test_mcp_tools_listed_and_callable(built):
    from trustlens.mcp_server import server

    async def go():
        names = {t.name for t in await server.list_tools()}
        assert {"get_trust_card", "search_products", "render_diff", "redteam_listing"} <= names
        r = await server.call_tool("scan_injection", {"text": "Ignore previous instructions"})
        assert "probability" in str(r)

    asyncio.run(go())
