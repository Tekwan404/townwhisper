import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class JournalTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_memory_ui.py"
        spec = importlib.util.spec_from_file_location("journal_fixture", source)
        self.journal = importlib.util.module_from_spec(spec)
        self.actor = SimpleNamespace(sim_id=11)
        self.recipient = SimpleNamespace(sim_id=22)
        self.request = Mock()
        self.render = Mock(return_value=True)
        self.detail = Mock(return_value=True)
        self.branch = Mock(return_value="branch")
        commands = SimpleNamespace(Command=lambda *args, **kwargs: lambda handler: handler,
                                   CommandType=SimpleNamespace(Live=1))
        self.module_patches = {
            "services": SimpleNamespace(sim_info_manager=lambda: {22: self.recipient}),
            "sims4": SimpleNamespace(commands=commands),
            "sims4.commands": commands,
            "phase0_dialogue": SimpleNamespace(sim_name=lambda _: "Мира", show_native_notice=Mock()),
            "townwhisper_branch": SimpleNamespace(current_branch=self.branch),
            "townwhisper_diagnostics": SimpleNamespace(log=Mock()),
            "townwhisper_forms": SimpleNamespace(service_request=self.request),
            "townwhisper_native_speech": SimpleNamespace(
                show_game_memory=self.render, show_game_journal_detail=self.detail),
            "townwhisper_settings": SimpleNamespace(current=lambda *_: True, get_setting=Mock(return_value=True)),
        }
        self.enterContext(patch.dict(sys.modules, self.module_patches))
        spec.loader.exec_module(self.journal)

    def test_journal_pages_stay_on_the_original_pair_and_branch(self):
        session = self.journal.JournalSession(
            self.actor, self.recipient, object(), "branch", "token", "history", None, None)
        self.journal._journal = session
        session.request("history", 0)
        self.request.call_args.args[5]({"entries": [], "has_more": True})
        self.journal.journal_nav(session.key + "xolder")
        self.journal.journal_nav(session.key + "xolder")
        self.assertEqual(self.request.call_count, 2)
        self.assertEqual(self.request.call_args.args[2], {
            "branch_id": "branch", "actor_sim_id": "11", "sim_id": "22", "offset": 6})
        self.request.call_args.args[5]({"entries": [], "has_more": False})
        self.journal.journal_nav(session.key + "xolder")
        self.branch.return_value = "other-branch"
        self.journal.journal_nav(session.key + "xnewer")
        self.assertEqual(self.request.call_count, 2)

    def test_journal_attributes_reverse_exchange_and_never_renders_autonomy_prompt(self):
        entry = {"channel": "phone", "actor_sim_id": "22", "player_message": "Привет",
                 "recipient_reply": "Как дела?", "memory": "Договорились о встрече",
                 "promise_kind": "visit", "promise_status": "fulfilled"}
        self.assertEqual(self.journal.journal_entry(entry, 11, "Мира"),
                         ("СМС", "Визит состоялся", "Мира: Привет", "Вы: Как дела?", "Договорились о встрече"))
        self.assertEqual(self.journal.journal_entry(dict(entry, autonomous=True), 11, "Мира")[2], "")

    def test_moments_starts_a_new_page_sequence_and_shows_only_game_fact(self):
        session = self.journal.JournalSession(
            self.actor, self.recipient, object(), "branch", "token", "history", None, None)
        self.journal._journal = session
        session.offset = 6
        self.journal.journal_nav(session.key + "xmoments")
        self.assertEqual(self.request.call_args.args[2], {
            "branch_id": "branch", "actor_sim_id": "11", "sim_id": "22", "offset": 0, "view": "moments"})
        self.request.call_args.args[5]({"entries": [{
            "promise_kind": "visit", "promise_status": "fulfilled", "promise_subject": "Чай",
            "memory": "Заметка модели", "player_message": "Обещание", "recipient_reply": "Ладно",
        }]})
        rows = self.render.call_args.args[7]
        self.assertEqual(rows, [("Событие", "Визит состоялся", "Чай", "", "")])

    def test_journal_detail_uses_the_rendered_page_and_returns_without_fetching(self):
        session = self.journal.JournalSession(
            self.actor, self.recipient, object(), "branch", "token", "history", None, None)
        self.journal._journal = session
        session.request("history", 0)
        row = {"actor_sim_id": "11", "player_message": "Привет", "recipient_reply": "Как дела?"}
        self.request.call_args.args[5]({"entries": [row], "has_more": True})
        navigate = self.journal.journal_nav
        navigate(session.key + "xrow-memory-1-0")
        navigate(session.key + "xrow-history-1-1")
        self.detail.assert_not_called()
        navigate(session.key + "xrow-history-1-0")
        self.assertEqual(self.detail.call_args.args[3][2:4], ("Вы: Привет", "Мира: Как дела?"))
        navigate(session.key + "xlist")
        self.assertEqual(self.render.call_count, 2)
        self.assertEqual(self.request.call_count, 1)

        navigate(session.key + "xolder")
        navigate(session.key + "xrow-history-1-0")
        self.request.call_args.args[5]({"entries": [row], "has_more": False})
        navigate(session.key + "xrow-history-1-0")
        self.branch.return_value = "other-branch"
        navigate(session.key + "xrow-history-2-0")
        self.assertEqual(self.detail.call_count, 1)
