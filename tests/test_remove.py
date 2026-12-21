import subprocess
import unittest
from pathlib import Path
from unittest import mock

from cobweb.core import host, remove
from cobweb.core.facts import Facts, Runtime
from cobweb.core.models import App


def app(source, package="pkg", exec_="", is_web_app=False):
    return App("id", "Name", source, package, "1", 1, "", "", exec=exec_, is_web_app=is_web_app)


def done(stdout="", code=0, stderr=""):
    return subprocess.CompletedProcess([], code, stdout, stderr)


class AppCommandTest(unittest.TestCase):
    def test_why_not_matches_command(self):
        web = app("local", exec_="chrome --app-id=a", is_web_app=True)
        self.assertIn("web app", remove.why_not(web))
        self.assertIn("by hand", remove.why_not(app("local", exec_="/opt/x/x")))

    def test_appimage_in_home_is_trashed(self):
        path = f"{Path.home()}/Apps/My Tool.AppImage"
        self.assertEqual(remove.app_command(app("local", exec_=f'"{path}" %U')), ("gio", "trash", path))

    def test_no_command_for_other_local_installs(self):
        for exec_ in ("/opt/x/tool", "/opt/x.AppImage", f"{Path.home()}/../x.AppImage", ""):
            self.assertEqual(remove.app_command(app("local", exec_=exec_)), (), exec_)
        self.assertEqual(remove.app_command(app("local", exec_="chrome --app-id=a", is_web_app=True)), ())


class ForceTest(unittest.TestCase):
    def test_only_the_protected_list_can_be_forced(self):
        self.assertTrue(remove.can_force(app("apt", "gdm3")))
        self.assertEqual(remove.app_command(app("apt", "gdm3")), ())
        for package in ("apt", "dpkg", "io.github.BlazeRed.Cobweb"):
            self.assertFalse(remove.can_force(app("flatpak", package)), package)
        self.assertFalse(remove.can_force(app("apt", "vlc")))
        self.assertFalse(remove.can_force(app("local", "gdm3", exec_="/opt/x")))

    def test_forced_apt_reports_protected(self):
        outputs = [done("Remv vlc [3]\nRemv gdm3 [1]\n"), done("10\n5\n")]
        with mock.patch.object(host, "run", side_effect=outputs):
            with mock.patch("cobweb.core.gpk.find", return_value="gpk"):
                planned = remove.plan(PlanTest.APT, force=True)
        self.assertEqual(planned.protected, ("gdm3",))
        self.assertTrue(planned.offer_snapshot)

    def test_cascade_on_apt_or_dpkg_is_never_forced(self):
        for package in ("apt", "dpkg:amd64"):
            with mock.patch.object(host, "run", return_value=done(f"Remv vlc [3]\nRemv {package} [1]\n")):
                with self.assertRaises(remove.RemoveError) as caught:
                    remove.plan(PlanTest.APT, force=True)
            self.assertNotIsInstance(caught.exception, remove.ProtectedError)


class PlanTest(unittest.TestCase):
    APT = ("pkexec", "apt-get", "remove", "-y", "vlc")

    def test_apt_lists_everything_removed(self):
        outputs = [done("Inst x\nRemv vlc [3.0]\nRemv vlc-plugin:i386 [3.0]\n"), done("10\n5\n")]
        with mock.patch.object(host, "run", side_effect=outputs):
            planned = remove.plan(self.APT)
        self.assertEqual(planned.packages, ("vlc", "vlc-plugin:i386"))
        self.assertEqual(planned.bytes_freed, 15 * 1024)
        self.assertEqual(planned.command, self.APT)

    def test_apt_refuses_protected_cascade(self):
        with mock.patch.object(host, "run", return_value=done("Remv vlc [3]\nRemv ubuntu-desktop-minimal [1]\n")):
            with self.assertRaisesRegex(remove.RemoveError, "ubuntu-desktop-minimal"):
                remove.plan(self.APT)

    def test_protected_snap(self):
        with self.assertRaises(remove.RemoveError):
            remove.plan(("pkexec", "snap", "remove", "snapd"))

    def test_flatpak_gets_installation(self):
        listing = "org.a.App\torg.a.App/x86_64/stable\tsystem\n"
        with mock.patch.object(host, "run", return_value=done(listing)):
            planned = remove.plan(("flatpak", "uninstall", "-y", "org.a.App"))
        self.assertEqual(planned.command, ("flatpak", "uninstall", "-y", "--system", "org.a.App"))

    def test_runtime_now_used_is_refused(self):
        found = Facts(runtimes=[Runtime("snap", "gtk", 1, ("some-app",))])
        with mock.patch("cobweb.core.facts.collect", return_value=found):
            with self.assertRaisesRegex(remove.RemoveError, "some-app"):
                remove.plan(("pkexec", "snap", "remove", "gtk"), runtime_check=[])


class RunTest(unittest.TestCase):
    PLAN = remove.Plan(("pkexec", "snap", "remove", "x"))

    def test_success_cancel_and_failure(self):
        with mock.patch.object(host, "run", return_value=done()) as run:
            self.assertTrue(remove.run(self.PLAN))
        run.assert_called_once_with(list(self.PLAN.command), timeout=None, watch=False)
        with mock.patch.object(host, "run", return_value=done(code=126)):
            self.assertFalse(remove.run(self.PLAN))
        with mock.patch.object(host, "run", return_value=done(code=1, stderr="boom")):
            with self.assertRaisesRegex(remove.RemoveError, "boom"):
                remove.run(self.PLAN)

    def test_failed_snapshot_stops_removal(self):
        with mock.patch("cobweb.core.gpk.find", return_value="gpk"):
            with mock.patch.object(host, "run", return_value=done(code=1)) as run:
                with self.assertRaisesRegex(remove.RemoveError, "nothing removed"):
                    remove.run(self.PLAN, snapshot=True)
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
