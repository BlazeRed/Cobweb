import unittest
from datetime import datetime, timedelta, timezone

from cobweb.core import facts, rules
from cobweb.core.models import App

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
OLD, RECENT = NOW - timedelta(days=200), NOW - timedelta(days=5)


def app(name, source="apt", package=None, size=100, last_used=None, usage_source="gnome"):
    return App(
        name, name, source, name.lower() if package is None else package, "1", size, "", "",
        last_used=last_used, usage_source=usage_source if last_used else None,
    )


class IgnoredTest(unittest.TestCase):
    def test_ignored_apps_and_their_revisions_are_not_suggested(self):
        found = rules.suggest(
            [app("keep", "snap", last_used=OLD), app("other", "snap", last_used=OLD)],
            facts.Facts(old_revisions=[facts.SnapRevision("keep", "10", 5)]), now=NOW, ignored=("snap:keep", "junk"),
        )
        self.assertEqual([s.target for s in found], ["other"])


class AppForTest(unittest.TestCase):
    def test_every_source_finds_its_app(self):
        for source in ("apt", "snap", "flatpak"):
            one = app("tool", source)
            suggestion = rules.Suggestion("unused", "tool", "", 0, rules.removal_command(source, one.package))
            self.assertEqual(rules.app_for(suggestion, [one]), (one, True), source)

    def test_old_revision_belongs_to_app_but_does_not_remove_it(self):
        one = app("tool", "snap")
        command = (*rules.removal_command("snap", one.package), "--revision=1")
        self.assertEqual(rules.app_for(rules.Suggestion("old-revision", "x", "", 0, command), [one]), (one, False))


class SourceTest(unittest.TestCase):
    def test_source_comes_from_command(self):
        for source, expected in (("apt", "apt"), ("snap", "snap"), ("flatpak", "flatpak"), ("local", "")):
            found = rules.Suggestion("unused", "x", "", 0, rules.removal_command(source, "x"))
            self.assertEqual(found.source, expected, source)


def suggest(apps, **kwargs):
    return rules.suggest(apps, facts.Facts(**kwargs), now=NOW)


class UsageRuleTest(unittest.TestCase):
    def test_unused_ranked_by_size_and_age(self):
        found = suggest([app("small", size=1, last_used=OLD), app("big", size=900, last_used=OLD),
                         app("fresh", last_used=RECENT)])
        self.assertEqual([(s.kind, s.target) for s in found], [("unused", "big"), ("unused", "small")])
        self.assertEqual(found[0].command, ("pkexec", "apt-get", "remove", "-y", "big"))

    def test_weak_signal_is_not_called_unused(self):
        [found] = suggest([app("tool", last_used=OLD, usage_source="atime")])
        self.assertEqual(found.kind, "no-recent-use")

    def test_no_record_needs_a_known_old_install(self):
        apps = [app("old"), app("new"), app("unknown")]
        found = suggest(apps, installed_before={"old": OLD, "new": RECENT})
        self.assertEqual([s.target for s in found], ["old"])

    def test_package_is_kept_if_one_of_its_apps_is_used(self):
        apps = [app("Writer", package="office", last_used=OLD), app("Calc", package="office", last_used=RECENT)]
        self.assertEqual(suggest(apps), [])

    def test_protected_default_browser_and_local_are_never_suggested(self):
        apps = [app("Files", package="nautilus", last_used=OLD), app("Desktop", package="ubuntu-desktop-minimal", last_used=OLD),
                app("browser_browser", "snap", "browser", last_used=OLD), app("pwa", "local", "", last_used=OLD)]
        self.assertEqual(suggest(apps, default_browser="browser_browser.desktop"), [])


    def test_system_apps_and_tools_are_never_suggested(self):
        apps = [app("Camera", last_used=OLD), app("Monitor", "flatpak", "org.example.Monitor", last_used=OLD)]
        found = suggest(
            apps,
            preinstalled=facts.parse_depends("ubuntu-desktop\n  Depends: camera\n |Recommends: <virtual>\n"),
            categories=facts.parse_categories("/x/Monitor.desktop:Categories=GTK;System;\n"),
        )
        self.assertEqual(found, [])

    def test_uncertain_suggestions_are_not_counted(self):
        found = suggest([app("tool", last_used=OLD, usage_source="atime")])
        self.assertTrue(found[0].uncertain)
        self.assertEqual(rules.total_bytes(found), 0)


    def test_reasons_for_one_app(self):
        old, pwa = app("old", last_used=OLD), app("pwa", "local", "")
        found = suggest([old, pwa])
        self.assertEqual(len(rules.reasons_for(old, found)), 1)
        self.assertEqual(rules.reasons_for(pwa, found), [])


class SpaceRuleTest(unittest.TestCase):
    def test_old_revision(self):
        text = "Name Version Rev Tracking Publisher Notes\nfoo 2 11 latest x -\nfoo 1 10 latest x disabled,classic\n"
        self.assertEqual(facts.parse_disabled_revisions(text), [("foo", "10")])
        [found] = suggest([], old_revisions=[facts.SnapRevision("foo", "10", 5)])
        [named] = suggest([], old_revisions=[facts.SnapRevision("foo", "10", 5, "1.0", "2.0")])
        self.assertIn("version 1.0; version 2.0 is in use", named.reason)
        self.assertEqual(found.command, ("pkexec", "snap", "remove", "foo", "--revision=10"))

    def test_snap_runtime_users(self):
        yamls = {"core1": "type: base\n", "core2": "type: base\n", "themes": "name: themes\n",
                 "old-theme": "name: old-theme\n", "foo": "base: core1\n"}
        connections = ("Interface Plug Slot Notes\ncontent[t] foo:t themes:t -\n"
                       "content[o] - old-theme:o -\n")
        self.assertEqual(
            facts.snap_runtimes(yamls, connections),
            {"core1": ("foo",), "core2": (), "themes": ("foo",), "old-theme": ()},
        )

    def test_flatpak_orphan_runtime(self):
        runtimes = facts.flatpak_runtimes(
            "org.example.App\torg.example.Platform/x86_64/2\n",
            "org.example.Platform/x86_64/1\t1.0 GB\norg.example.Platform/x86_64/2\t1.0 GB\n"
            "org.example.Sdk/x86_64/2\t1.0 GB\norg.example.Platform.GL/x86_64/1\t1.0 MB\n",
        )
        found = suggest([], runtimes=runtimes)
        self.assertEqual([s.target for s in found], ["org.example.Platform/x86_64/1"])
        self.assertEqual(rules.total_bytes(found + found), 10**9)

    def test_duplicate_suggests_least_recently_used_copy(self):
        [found] = suggest([app("Player", last_used=RECENT), app("player", "flatpak", "org.example.Player")])
        self.assertEqual((found.kind, found.command[-1]), ("duplicate", "org.example.Player"))


if __name__ == "__main__":
    unittest.main()
