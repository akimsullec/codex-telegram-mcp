import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import server
from core import TelegramService
from vault import initial_state


class HistorySearchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = initial_state()
        self.saved = []
        self.transport = AsyncMock()
        self.service = TelegramService(
            self.state,
            lambda s: self.saved.append(copy.deepcopy(s)),
            self.transport,
            Path(self.tmp.name),
        )
        for alias, ident in (("a", 1), ("b", 2), ("second-a", 1)):
            self.state["chats"][alias] = {
                "alias": alias,
                "chat_id": ident,
                "title": alias,
                "allowed_at": 100,
                "kind": "user",
                "peer": {},
            }

    def test_permission_requires_confirmation_and_persists(self):
        with self.assertRaises(PermissionError):
            self.service.set_history_access(True, False)
        self.assertFalse(self.state["history_enabled"])
        self.service.set_history_access(True, True)
        self.assertTrue(self.saved[-1]["history_enabled"])
        self.service.set_history_access(False, False)
        self.assertFalse(self.saved[-1]["history_enabled"])

    async def test_disabled_search_has_no_network(self):
        with self.assertRaises(PermissionError):
            await self.service.search_history("contract")
        self.transport.search.assert_not_called()

    async def test_mcp_gate_blocks_before_client_creation(self):
        with (
            patch.object(server, "PRIVATE", Path(self.tmp.name)),
            patch.object(server, "auth_configured", return_value=True),
            patch("transport.make_client") as make_client,
            self.assertRaises(PermissionError),
        ):
            await server.search_history("contract")
        make_client.assert_not_called()

    async def test_search_validation_limits(self):
        self.service.set_history_access(True, True)
        with self.assertRaises(ValueError):
            self.service.set_history_access("true", True)
        with self.assertRaises(ValueError):
            await self.service.search_history("x", limit_per_chat=51)
        self.transport.search.assert_not_called()

    async def test_search_unique_chats_both_directions_and_pages(self):
        self.service.set_history_access(True, True)
        self.transport.search.return_value = [
            {"id": i, "date": 10, "text": "contract", "outgoing": i % 2 == 0}
            for i in (4, 3, 2)
        ]
        result = await self.service.search_history("contract", limit_per_chat=2)
        self.assertEqual(self.transport.search.await_count, 2)
        self.assertEqual(
            [c.args[0]["chat_id"] for c in self.transport.search.await_args_list],
            [1, 2],
        )
        self.assertEqual(result["chats"][0]["next_before_id"], 3)
        self.assertTrue(result["chats"][0]["messages"][0]["outgoing"])
        self.assertFalse(result["marks_as_read"])

    async def test_invalid_query_and_cursors_do_not_fetch(self):
        self.service.set_history_access(True, True)
        for query, cursors in (("", {}), ("x", {"999": 10}), ("x", {"1": -1})):
            with self.assertRaises(ValueError):
                await self.service.search_history(query, before_ids=cursors)
        self.transport.search.assert_not_called()

    async def test_cursor_and_revocation(self):
        self.service.set_history_access(True, True)
        self.transport.search.return_value = []
        await self.service.search_history("x", before_ids={"1": 8})
        self.assertEqual(self.transport.search.await_args_list[0].args[3], 8)
        self.service.revoke_chat("a")
        self.transport.search.reset_mock()
        await self.service.search_history("x")
        self.assertEqual(self.transport.search.await_count, 1)
        self.assertEqual(self.transport.search.await_args.args[0]["chat_id"], 2)

    async def test_history_view_includes_outgoing(self):
        self.service.set_history_access(True, True)
        self.transport.read.return_value = [{"id": 1, "date": 1, "outgoing": True}]
        result = await self.service.read("a", history=True)
        self.assertTrue(result["messages"][0]["outgoing"])
        self.assertTrue(self.transport.read.await_args.kwargs["include_outgoing"])

    async def test_disabling_blocks_subsequent_search(self):
        self.service.set_history_access(True, True)
        self.service.set_history_access(False)
        with self.assertRaises(PermissionError):
            await self.service.search_history("contract")
        self.transport.search.assert_not_called()

    async def test_chat_paging_is_explicit(self):
        self.service.set_history_access(True, True)
        for i in range(3, 23):
            self.state["chats"][str(i)] = self.state["chats"]["a"] | {"chat_id": i}
        self.transport.search.return_value = []
        first = await self.service.search_history("contract")
        self.assertEqual(len(first["chats"]), 20)
        self.assertEqual(first["next_chat_offset"], 20)
        second = await self.service.search_history("contract", chat_offset=20)
        self.assertEqual(len(second["chats"]), 2)
        self.assertIsNone(second["next_chat_offset"])

    async def test_chat_error_is_reported_without_exposing_error_text(self):
        self.service.set_history_access(True, True)
        self.transport.search.side_effect = [RuntimeError("private error"), []]
        result = await self.service.search_history("contract")
        self.assertEqual(result["chats"][0]["error"], "search_failed")
        self.assertEqual(len(result["chats"]), 2)
        self.assertNotIn("private error", str(result))
