import json
import os
import socket
import subprocess
import tempfile
import unittest
import venv
import zipfile
from pathlib import Path

import pexpect

ROOT = Path(__file__).resolve().parents[1]
# The fake client records sanitized requests in a disposable directory.
FAKE = """
import json
class InferenceClient:
    def __init__(self,*a,**k): pass
    async def models(self):
        import os
        return [dict(name=n,runtime="mlx",path=os.getcwd()) for n in ("v3","fresh","slot-v1")]
    async def submit(self,model,context):
        with open('alias','w') as f: f.write(model)
        with open('requests','a') as f: print(json.dumps(context),file=f)
        return self
    async def result(self):
        with open('prediction') as f: s=f.read()
        return dict(output=s,model_load_seconds=0,inference_seconds=0)
"""


class Shell(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        venv.EnvBuilder(with_pip=False, symlinks=True).create(self.d / "venv")
        site = next((self.d / "venv/lib").glob("python*/site-packages"))
        (site / "gpu_pipeline.py").write_text(FAKE)
        self.sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.sock.close)
        self.address = self.d / "gpu.sock"
        self.sock.bind(str(self.address))
        self.address.chmod(0o600)
        self.start()

    def start(self):
        env = dict(
            {k: v for k, v in os.environ.items() if not k.startswith("ZSHART_")},
            ZSHART_MODEL="",
            HOME=str(self.d),
            ZSHART_INTENTS="legacy",  # frozen command-output fixtures
            ZSHART_PROVIDER="gpupipeline",
            ZSHART_FALLBACK="off",
            ZSHART_SOCKET=str(self.address),
            GPU_PYTHON=str(self.d / "venv/bin/python"),
            TERM="dumb",
            PS1="READY> ",
        )
        self.z = pexpect.spawn(
            "/bin/zsh",
            ["-if"],
            cwd=str(self.d),
            env=env,
            encoding="utf8",
            timeout=6,
            echo=False,
        )
        self.addCleanup(self.z.close, force=True)
        self.z.expect_exact("READY> ")
        self.runline(f"source '{ROOT}/zshart.zsh'")

    def runline(self, s):
        self.z.sendline(s)
        self.z.expect_exact("READY> ")
        return self.z.before

    def predict(self, s):
        (self.d / "prediction").write_text(s)

    def test_local_version_question(self):
        expected = subprocess.check_output(
            ["/bin/zsh", ROOT / "zshart", "--version"], text=True
        ).strip()
        for line in (
            "what version of zshart do i have",
            "which version of Zshart is installed",
            "what zshart version am I running",
            "zshart-ask 'what version of zshart do i have?'",
        ):
            with self.subTest(line=line):
                self.assertIn(expected, self.runline(line))
        self.assertFalse((self.d / "requests").exists())

    def test_question_openers(self):
        self.predict("pwd")
        self.runline("export ZSHART_SUGGESTIONS=on")
        questions = [
            "what version of python do I have",
            "which process is using port 3000",
            "who owns notes.txt",
            "where can I see the logs",
            "how do I check my directory",
            "why is my disk full",
            "when did I log in",
        ]
        for line in questions:
            self.runline(line)
        self.assertEqual(
            [
                json.loads(json.loads(line)["messages"][1]["content"])["request"]
                for line in (self.d / "requests").read_text().splitlines()
            ],
            questions,
        )

    def test_native_question_words(self):
        self.assertIn("/bin/zsh", self.runline("which zsh"))
        self.assertIn("/bin/zsh", self.runline("which -a zsh"))
        self.assertIn("/bin/zsh", self.runline("where zsh"))
        self.runline("who -a")
        self.runline("which python pip")
        self.runline("which is zsh | cat")
        self.runline("what version of zshart >out 2>&1")
        self.runline("what version of zshart -v")
        self.runline("what version of zshart; true")
        self.runline("what version of zshart $(print test)")
        (self.d / "version").write_text("@(#)native-version\\n")
        self.assertIn("native-version", self.runline("what version of zshart"))
        self.assertFalse((self.d / "requests").exists())

    def test_question_precedence(self):
        (self.d / "version").symlink_to("absent")
        line = "what version of zshart do i have"
        self.assertIn("what:", self.runline(line))
        (self.d / "version").unlink()
        self.runline("zshart-config disable")
        self.assertIn("what:", self.runline(line))
        self.runline(f"function which {{ print custom }}; source '{ROOT}/zshart.zsh'")
        self.assertIn("custom", self.runline("which version of zshart is installed"))
        self.assertFalse((self.d / "requests").exists())

    def test_reload_what(self):
        previous = self.d / "zshart.zsh"
        previous.write_text('function what { command_not_found_handler what "$@"; }')
        self.runline(f"source '{previous}'; source '{ROOT}/zshart.zsh'")
        self.assertIn(
            "literal-id", self.runline("printf '@(#)literal-id\\n' > id; what id")
        )
        self.runline(f"function what {{ print custom }}; source '{ROOT}/zshart.zsh'")
        self.assertIn("custom", self.runline("what time id it"))

    def test_what_time(self):
        for question in ("what time id it", "what time is it", "what TIME IS IT"):
            output = self.runline(question)
            self.assertIn("zshart → /bin/date", output)
            self.assertNotIn("Run ", output)
        (self.d / "id").write_bytes(b"@(#)literal-id\n")
        self.assertIn("literal-id", self.runline("what time id it"))
        self.assertIn("literal-id", self.runline("what id"))
        self.assertFalse((self.d / "requests").exists())

    def test_absolute_navigation(self):
        target = self.d.resolve() / "long directory name with spaces and 雪"
        target.mkdir()
        request = f"go to '{target}'"
        self.assertIn(
            "suggestion only", self.runline("ZSHART_SUGGESTIONS=on " + request)
        )
        self.z.sendline(request)
        self.z.expect_exact(f"Run cd -- '{target}'?")
        self.runline("n")
        self.assertNotIn(target.name, self.runline("pwd"))
        self.z.sendline(request)
        self.z.expect_exact(f"Run cd -- '{target}'?")
        self.runline("y")
        self.assertIn(str(target), self.runline("pwd"))
        self.assertNotIn(target.name, self.runline("print -l -- ${_za_history[@]}"))
        self.assertFalse((self.d / "requests").exists())
        self.assertFalse((target / "requests").exists())

    def test_absolute_navigation_refusals(self):
        base = self.d.resolve()
        target = base / "directory"
        target.mkdir()
        (target / "child").mkdir()
        (base / "alias").symlink_to(target)
        (base / "plain").write_text("fixture")
        for name in ("absent", "plain", "alias", "alias/child", "directory/.."):
            self.assertIn(
                "existing absolute directory", self.runline(f"go to {base}/{name}")
            )
        self.z.sendline(f"go to {target}")
        self.z.expect_exact(f"Run cd -- {target}?")
        target.rename(base / "original")
        target.mkdir()
        self.assertIn("cancelled", self.runline("y"))
        self.assertNotIn(str(target), self.runline("pwd"))
        self.assertFalse((base / "requests").exists())

    def test_volume_and_time(self):
        self.assertIn("/bin/date", self.runline("current time"))
        self.assertIn("invalid volume", self.runline("go to ../bad volume"))
        self.assertIn(
            "no unique mounted", self.runline("find MissingXYZ volume and go there")
        )
        self.assertIn(
            "prediction", self.runline("touch prediction; find . -name prediction")
        )
        self.assertFalse((self.d / "requests").exists())

    @unittest.skipUnless(os.path.ismount("/Volumes/RAIDS"), "requires RAIDS mount")
    def test_live_volume(self):
        for request in (
            "go to RAIDS volume",
            "find RAIDS Volume and go there",
            "search for the RAIDS volume and go there",
        ):
            self.z.sendline(request)
            self.z.expect_exact("Run cd -- /Volumes/RAIDS?")
            self.runline("y")
            self.assertIn("/Volumes/RAIDS", self.runline("pwd"))
            self.runline("cd ~")
        self.z.sendline("go to RAIDS volume")
        self.z.expect_exact("Run cd -- /Volumes/RAIDS?")
        self.runline("n")
        self.assertIn(str(self.d), self.runline("pwd"))
        self.assertIn(
            "suggestion only", self.runline("ZSHART_SUGGESTIONS=on go to RAIDS volume")
        )
        self.assertIn(str(self.d), self.runline("pwd"))
        self.assertFalse((self.d / "requests").exists())

    def test_last_editor(self):
        (self.d / ".zshrc").write_text("private example")
        for phrase in (
            "whatt user last edited .zshrc",
            "the user last edited .zshrc",
            "what user last edited .zshrc",
            "who last modified .zshrc",
        ):
            out = self.runline(phrase)
            self.assertIn("Last editor unknown", out)
            self.assertIn("Owner:", out)
            self.assertIn("Modified:", out)
            self.assertNotIn("private example", out)
        self.assertFalse((self.d / "requests").exists())

    def test_startup_metadata_from_other_directory(self):
        rc = self.d / ".zshrc"
        rc.write_text("private example")
        work = self.d / "llms"
        work.mkdir()
        self.runline("unset ZDOTDIR; cd llms")
        query = "whatt user last edited .zshrc"
        self.assertIn(str(rc), self.runline(query))
        self.assertIn("cannot inspect", self.runline("who last edited ./.zshrc"))
        custom = self.d / "custom"
        custom.mkdir()
        (custom / ".zshrc").write_text("custom")
        self.runline('ZDOTDIR="$HOME/custom"')
        self.assertIn("custom/.zshrc", self.runline(query))
        local = work / ".zshrc"
        local.write_text("local")
        self.assertIn("llms/.zshrc", self.runline(query))
        self.assertIn(str(rc), self.runline("who last edited '~/.zshrc'"))
        local.unlink()
        local.symlink_to("missing")
        self.assertIn("not a link", self.runline(query))
        self.assertFalse((work / "requests").exists())

    def test_login_summary(self):
        from local_requests import login_summary

        fixture = (
            "reboot    ~                         Thu Dec 31 2026 03:04\n"
            "testuser ttys007  192.0.2.1        Thu Dec 31 2026 01:58 - 02:12\n"
            "other    console                   Wed Dec 30 2026 11:27\n"
        )
        self.assertEqual(
            login_summary(fixture),
            "Latest recorded session: testuser on ttys007, Thu Dec 31 2026 01:58 (local time)",
        )
        self.assertIsNone(login_summary("wtmp begins Thu Dec 31 2026 01:00"))

    def test_recent_login(self):
        self.assertIn("which login", self.runline("whendid they log in"))
        for phrase in (
            "who logged in last",
            "whoss logged in last",
            "whendid they log in",
        ):
            out = self.runline(phrase)
            self.assertRegex(out, "Latest recorded session|no recognizable console")
            self.assertNotIn("whoami", out)
        self.assertNotIn("zshart", self.runline("who -q"))
        self.assertFalse((self.d / "requests").exists())

    def test_time_keyword(self):
        self.predict("ls -a wrong")
        for phrase in (
            "time in china",
            "time  in   Beijing",
            "time in Asia/Shanghai",
            "what time is it in China",
            "zshart-ask time in shanghai",
        ):
            out = self.runline(phrase)
            self.assertRegex(out, r"\d{2}:\d{2}:\d{2} CST")
            self.assertNotIn("Run /", out)
        self.assertIn("unknown time zone", self.runline("time in Atlantis"))
        self.assertIn("native-ok", self.runline("time print native-ok"))
        self.assertFalse((self.d / "requests").exists())

    def test_directory_watch(self):
        logs = self.d / "log files"
        logs.mkdir()
        f = logs / "sample.log"
        f.write_text("initial")
        self.z.sendline("live view of files being edited in log files")
        self.z.expect_exact("n cancel")
        self.z.sendline("y")
        self.z.expect_exact("Ctrl-C to stop.")
        f.write_text("private sample contents")
        self.z.expect_exact("modified 'sample.log'")
        self.assertNotIn("private sample contents", self.z.before)
        f.unlink()
        self.z.expect_exact("removed 'sample.log'")
        self.z.sendcontrol("c")
        self.z.expect_exact("READY> ")
        self.assertNotIn("Traceback", self.z.before)
        self.assertIn("still-alive", self.runline("print still-alive"))
        self.assertFalse((self.d / "requests").exists())
        self.assertIn(
            "suggestion only",
            self.runline("ZSHART_SUGGESTIONS=on zshart-ask watch changes in log files"),
        )

    def test_directory_tail_declined(self):
        (self.d / "logs").mkdir()
        self.predict("tail -f logs")
        self.assertIn("tail needs a file", self.runline("zzfollow logs"))
        self.predict("sudo tail -f logs")
        self.assertIn("tail needs a file", self.runline("zzfollow logs"))

    def test_local_inspection(self):
        self.assertIn("PID PPID", self.runline("show processes named zsh"))
        self.assertIn("No running process", self.runline("is zzzzzexample running"))
        self.assertIn("JST", self.runline("what time is it in Tokyo"))
        self.assertIn("unknown time zone", self.runline("what time is it in Fake/Zone"))
        self.assertIn("+00:00", self.runline("convert noon to UTC time"))
        self.z.sendline("what processes use port 8080")
        self.z.expect_exact("Run /usr/sbin/lsof -nP -i:8080?")
        self.runline("n")
        self.assertFalse((self.d / "requests").exists())

    def test_child_directory(self):
        (self.d / "my docs").mkdir()
        (self.d / "aliasdir").symlink_to("my docs")
        self.assertIn("specify a local directory", self.runline("go into aliasdir"))
        self.assertIn("specify a local directory", self.runline("go into .."))
        self.z.sendline("go into my docs")
        self.z.expect_exact("Run cd -- './my docs'?")
        self.runline("y")
        self.assertIn("/my docs", self.runline("pwd"))
        self.assertFalse((self.d / "requests").exists())

    def test_archive_and_text(self):
        with zipfile.ZipFile(self.d / "old data.zip", "w") as archive:
            archive.writestr("example.txt", "hello")
        file = self.d / "my draft.md"
        file.write_text("first second\n")
        for request, cmd, answer in [
            ("list contents of old data.zip", "/usr/bin/tar -tf", "example.txt"),
            ("verify integrity of old data.zip", "/usr/bin/unzip -t", "example.txt"),
            (
                "calculate checksum of old data.zip",
                "/usr/bin/shasum -a 256",
                "./old data.zip",
            ),
            ("extract column two from my draft.md", "/usr/bin/awk", "second"),
            ("convert my draft.md to uppercase", "/usr/bin/awk", "FIRST SECOND"),
        ]:
            self.z.sendline("zshart-ask " + request)
            self.z.expect_exact("Run " + cmd)
            self.z.expect_exact("n cancel]")
            self.assertIn(answer, self.runline("y"))
        self.assertFalse((self.d / "example.txt").exists())
        self.assertEqual(file.read_text(), "first second\n")
        self.assertFalse((self.d / "requests").exists())
        self.assertIn("specify one literal", self.runline("list contents of -bad"))
        self.assertIn(
            "suggestion only",
            self.runline(
                "ZSHART_SUGGESTIONS=on zshart-ask list contents of old data.zip"
            ),
        )

    def test_session(self):
        self.predict("touch marker")
        self.z.sendline("zztouch marker")
        self.z.expect_exact("s session")
        self.runline("s")
        self.assertTrue((self.d / "marker").exists())
        self.assertNotIn("cancel", self.runline("zztouch marker"))
        self.start()
        self.z.sendline("zztouch marker")
        self.z.expect_exact("s session")
        self.runline("a")
        self.start()
        self.assertNotIn("cancel", self.runline("zztouch marker"))
        file = self.d / ".config/zshart/grants.json"
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.runline("zshart-grants revoke " + json.loads(file.read_text())[0])
        self.assertEqual(json.loads(file.read_text()), [])

    def test_encoding_switch(self):
        self.predict("pwd")
        self.runline("zzinspect 'my folder'")
        self.runline("ZSHART_REQUEST_ENCODING=argv-v1 zzinspect 'my folder'")
        self.runline("zzinspect 'my folder'")
        requests = [
            json.loads(json.loads(line)["messages"][1]["content"])["request"]
            for line in (self.d / "requests").read_text().splitlines()
        ]
        self.assertEqual(
            requests,
            [
                "zzinspect 'my folder'",
                ["zzinspect", "my folder"],
                "zzinspect 'my folder'",
            ],
        )

    def test_history_and_typo(self):
        self.runline("echo abc")
        self.runline("echo password123")
        self.assertFalse((self.d / "requests").exists())
        (self.d / "documnts").write_text("fixture")
        self.predict("cat documents")
        self.assertIn("fixture", self.runline("cta documnts"))
        req = json.loads((self.d / "requests").read_text())["messages"]
        self.assertIn("Zsh", req[0]["content"])
        self.assertIn("echo abc", req[1]["content"])
        self.assertNotIn("password", req[1]["content"])
        self.predict("cat documents")
        self.assertIn("declined", self.runline("zzread documnts"))

    def test_invalid_typo_prediction(self):
        for prediction in (
            "   ",
            "<think>nothing</think>",
            "<think>ls",
            "ls\npwd",
            "ls '",
            "ls > marker",
            "unknown",
            "pwd",
            "ls " + "a" * 1024,
        ):
            with self.subTest(prediction=prediction):
                self.predict(prediction)
                output = self.runline("lss")
                self.assertNotIn("zshart →", output)
                self.assertIn("status=127", self.runline("echo status=$?"))
                self.assertFalse((self.d / "marker").exists())

    def test_denial(self):
        (self.d / "keep").touch()
        self.predict("rm keep")
        self.z.sendline("zzdelete keep")
        self.z.expect_exact("n cancel")
        self.runline("a")
        self.assertTrue((self.d / "keep").exists())
        self.predict("ls > surprise")
        self.assertIn("declined unsupported", self.runline("zzlist"))
        self.runline("zshart-config suggestions on")
        self.assertIn("suggestion only", self.runline("zzlist"))
        self.assertFalse((self.d / "surprise").exists())
        self.predict("")
        self.assertIn("gpupipeline returned an empty response", self.runline("zzlist"))

    def test_default_model_and_override(self):
        self.predict("pwd")
        self.runline("zzwhere")
        self.assertEqual((self.d / "alias").read_text(), "v3")
        self.runline("export ZSHART_MODEL=fresh")
        self.runline("zzwhere")
        self.assertEqual((self.d / "alias").read_text(), "fresh")

    def test_disable_and_reset(self):
        self.runline("export ZSHART_MODEL=absent")
        self.z.sendline("zzmissing")
        self.z.expect_exact("gpupipeline:")
        self.z.expect_exact("s disable session")
        self.runline("s")
        self.assertIn("Disabled for this session", self.runline("zshart-config status"))
        self.assertNotIn("disable session", self.runline("zzmissing"))
        self.start()
        self.runline("export ZSHART_MODEL=absent")
        self.z.sendline("zzmissing")
        self.z.expect_exact("d disable until enabled")
        self.runline("d")
        self.start()
        self.assertIn("Disabled until enabled", self.runline("zshart-config status"))
        self.assertNotIn("zshart →", self.runline("zzmissing"))
        self.runline("zshart-config enable")
        self.assertIn("Ready: gpupipeline", self.runline("zshart-config status"))
        self.runline("zshart-config reset")
        self.assertFalse((self.d / ".config/zshart/config.json").exists())

    def test_noninteractive(self):
        result = subprocess.run(
            ["/bin/zsh", "-fc", f"source '{ROOT}/zshart.zsh'; zzmissing"],
            check=False,
            cwd=self.d,
            env={"HOME": str(self.d), "PATH": "/usr/bin:/bin"},
            capture_output=True,
            timeout=3,
        )
        self.assertEqual(result.returncode, 127)
        self.assertFalse((self.d / "requests").exists())

    def test_reload_over_previous_client(self):
        self.runline("unfunction zshart-config; oldfd=$_za_fd")
        self.runline(f"source '{ROOT}/zshart.zsh'")
        self.assertIn("Ready: gpupipeline", self.runline("zshart-config"))
        self.assertIn(
            "same channel",
            self.runline('[[ $_za_fd == $oldfd ]] && print "same channel"'),
        )
        self.assertIn(
            "hooks=1", self.runline("print hooks=${#${(M)precmd_functions:#_za_after}}")
        )
        self.predict("pwd")
        self.assertIn("zshart →", self.runline("zzwhere"))

    def test_prompt_and_builtin_collision(self):
        self.predict("ls logs")
        self.runline("zshart-config suggestions on")
        result = self.runline("where is logs")
        self.assertIn("find . -name logs", result)
        self.assertNotIn("Run /bin/ls", result)
        self.assertIn("/bin/zsh", self.runline("where zsh"))
        self.predict("pwd")
        self.runline("what is my current directory")
        self.runline("zshart-ask echo hello world")
        self.predict("grep gpg .")
        out = self.runline("find files with the word gpg in them in current dir")
        self.assertIn("grep -IlwF -- gpg", out)
        self.assertNotIn("Run /", out)
        self.assertIn("./prediction", self.runline("find . -name prediction"))
        (self.d / "my notes.txt").write_text("file fixture")
        self.predict("cat 'my notes.txt'")
        self.assertIn("file fixture", self.runline("zzread 'my notes.txt'"))
        requests = [
            json.loads(json.loads(line)["messages"][1]["content"])["request"]
            for line in (self.d / "requests").read_text().splitlines()
        ]
        self.assertEqual(
            requests,
            [
                "where is logs",
                "what is my current directory",
                "echo hello world",
                "zzread 'my notes.txt'",
            ],
        )

    def test_directory_grep_and_feedback(self):
        self.predict("grep gpg .")
        self.assertIn("grep needs files", self.runline("zzsearch gpg"))
        self.predict("ls")
        self.assertIn("restate the request", self.runline("not quite"))
        self.assertEqual(len((self.d / "requests").read_text().splitlines()), 1)

    def test_search_approval_and_suggestion_override(self):
        self.predict("grep gpg .")
        prompt = "find files with the word gpg in them in current dir"
        (self.d / "match.txt").write_text("using gpg")
        (self.d / "other.txt").write_text("gpg2")
        self.z.sendline(prompt)
        self.z.expect_exact("Run /usr/bin/find")
        self.z.expect_exact("n cancel")
        self.assertNotIn("./match.txt", self.runline("n"))
        self.z.sendline(prompt)
        self.z.expect_exact("n cancel")
        result = self.runline("y")
        self.assertIn("./match.txt", result)
        self.assertNotIn("./other.txt", result)
        self.runline("zshart-config suggestions on")
        self.start()
        self.assertIn("suggestion only", self.runline(prompt))
        self.runline("export ZSHART_SUGGESTIONS=off")
        self.predict("ls > surprise")
        self.assertIn("declined unsupported", self.runline("zzlist"))
        self.assertFalse((self.d / "surprise").exists())

    def test_disable_across_shells(self):
        first = self.z
        self.start()
        second = self.z
        self.runline("zshart-config disable")
        self.z = first
        self.runline("echo disabled-period")
        self.assertIn("is not found", self.runline("where is missing"))
        self.assertNotIn("disabled-period", self.runline("print -r -- $_za_history"))
        self.z = second
        self.runline("zshart-config enable")
        self.z = first
        self.predict("pwd")
        self.runline("zzwhere")
        self.assertNotIn("disabled-period", (self.d / "requests").read_text())

    def test_fixed_search_preserves_names(self):
        self.predict("grep word .")
        (self.d / "list").touch()
        self.assertIn("declined", self.runline("list files with the word foo here"))
        (self.d / "foo").symlink_to("missing")
        self.assertIn("declined", self.runline("zzfind files with the word foo here"))
        self.assertIn("declined", self.runline("show files with the word foo here"))

    def test_permission_repair(self):
        folder = self.d / ".config/zshart"
        folder.mkdir(mode=0o700, parents=True)
        config = folder / "config.json"
        config.write_text("{}")
        config.chmod(0o644)
        self.predict("pwd")
        self.runline("zzwhere")
        self.assertFalse((self.d / "requests").exists())
        config.chmod(0o600)
        self.assertIn("zshart →", self.runline("zzwhere"))

    def test_local_listing_after_typo(self):
        self.predict("ls -l")
        self.assertIn("zshart → /bin/ls -l", self.runline("lss -l"))
        self.predict("ls > surprise")
        for request in ("show files", "list files", r"show\ files"):
            result = self.runline(request)
            self.assertIn("zshart → /bin/ls", result)
            self.assertIn("prediction", result)
        self.assertEqual(len((self.d / "requests").read_text().splitlines()), 1)
        self.assertIn("declined unsupported", self.runline("show files elsewhere"))
        self.assertFalse((self.d / "surprise").exists())
        (self.d / "files").symlink_to("missing")
        self.assertNotIn("zshart →", self.runline("show files"))

    def test_short_search_without_provider(self):
        self.runline("export GPU_PYTHON=/missing")
        (self.d / "yes.txt").write_text("at home")
        (self.d / "no.txt").write_text("homework")
        (self.d / "nested").mkdir()
        (self.d / "nested/hidden.txt").write_text("home")
        self.z.sendline("find files with word home")
        self.z.expect_exact("Run /usr/bin/find")
        self.z.expect_exact("n cancel")
        out = self.runline("y")
        self.assertIn("./yes.txt", out)
        self.assertNotIn("no.txt", out)
        self.assertNotIn("hidden.txt", out)
        self.assertFalse((self.d / "requests").exists())

    def test_local_privacy_diagnostics(self):
        for fixture, reason in (
            ("password-example", "protected credential"),
            ("a" * 28, "28 or more"),
            ("https://example@localhost", "URL"),
            ("curl --cookie fixture", "cookie"),
            ("tool -p example", "short option"),
            ("example\u00a0word", "nonprinting"),
            ("x" * 1025, "1,024"),
        ):
            with self.subTest(reason=reason):
                out = self.runline(f"zshart-ask 'inspect {fixture}'")
                diagnostic = out.split("zshart declined locally:", 1)[-1]
                self.assertIn(reason, diagnostic)
                self.assertIn("Nothing sent to a model.", diagnostic)
                self.assertNotIn(fixture, diagnostic)
        self.assertFalse((self.d / "requests").exists())
        self.predict("pwd")
        self.runline("zzwhere")
        self.assertNotIn("inspect", (self.d / "requests").read_text())

    def test_startup_assignment_is_private(self):
        rc = self.d / ".zshrc"
        rc.write_text("# unchanged")
        assignment = "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1"
        self.z.sendline(f"put export {assignment} in .zshrc")
        self.z.expect_exact("p permanent / n cancel")
        out = self.runline("n")
        self.assertIn("variable assignments may contain secrets", out)
        self.assertNotIn(assignment, out.split("zshart declined locally:", 1)[1])
        self.assertIn("status=127", self.runline("echo status=$?"))
        self.assertEqual(rc.read_text(), "# unchanged")
        self.assertFalse((self.d / "requests").exists())
        self.predict("pwd")
        self.runline("zzwhere")
        self.assertNotIn(assignment, (self.d / "requests").read_text())

    def test_private_export_once(self):
        rc = self.d / ".zshrc"
        rc.write_text("# initial\n")
        rc.chmod(0o600)
        cmd = "put export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1 in .zshrc"
        self.runline("zshart-config privacy CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS once")
        self.z.sendline(cmd)
        self.z.expect_exact("in plain text? [y/N]")
        self.runline("n")
        self.assertEqual(rc.read_text(), "# initial\n")
        self.cancel_privacy(cmd)
        self.runline("zshart-config privacy CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS once")
        self.z.sendline(cmd)
        self.z.expect_exact("in plain text? [y/N]")
        self.runline("y")
        self.assertIn("export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1", rc.read_text())
        self.assertFalse((self.d / "requests").exists())

    def test_assignment_scopes(self):
        cmd = "zzcheck FEATURE=somevalue"
        self.predict("pwd")
        for scope in ("session", "hour", "day", "permanent"):
            self.runline("zshart-config privacy FEATURE " + scope)
            self.z.sendline(cmd)
            self.z.expect_exact("n cancel")
            self.runline("n")
            self.assertNotIn(
                "somevalue", (self.d / ".config/zshart/privacy.json").read_text()
            )
            self.start()
            if scope == "session":
                self.cancel_privacy(cmd)
            else:
                self.z.sendline(cmd)
                self.z.expect_exact("n cancel")
                self.runline("n")
            self.runline("zshart-config privacy FEATURE revoke")
            self.cancel_privacy(cmd)

    def cancel_privacy(self, cmd):
        self.z.sendline(cmd)
        self.z.expect_exact("p permanent / n cancel")
        self.assertIn("declined locally", self.runline("n"))

    def test_private_mode_and_inline(self):
        rc = self.d / ".zshrc"
        rc.write_text("# preserve")
        rc.chmod(0o644)
        cmd = "put export FEATURE=demo in .zshrc"
        self.z.sendline(cmd)
        self.z.expect_exact("p permanent / n cancel")
        self.assertIn("mode 600", self.runline("s"))
        self.assertEqual(rc.read_text(), "# preserve")
        self.assertIn("FEATURE session", self.runline("zshart-config privacy list"))
        self.runline("zshart-config privacy revoke-all")
        self.cancel_privacy(cmd)

    def test_cross_shell_revoke_all(self):
        self.predict("touch marker")
        self.z.sendline("zztouch marker")
        self.z.expect_exact("s session")
        self.runline("s")
        self.runline("zshart-config privacy FEATURE session")
        first = self.z
        self.start()
        second = self.z
        self.runline("zshart-grants revoke-all")
        self.z = first
        self.assertIn("FEATURE session", self.runline("zshart-config privacy list"))
        self.z.sendline("zztouch marker")
        self.z.expect_exact("s session")
        self.runline("n")
        self.z = second
        self.runline("zshart-config privacy revoke-all")
        self.z = first
        self.assertNotIn("FEATURE session", self.runline("zshart-config privacy list"))

    def test_independent_bulk_revoke(self):
        self.runline("zshart-config privacy FLAG permanent")
        self.predict("touch marker")
        self.z.sendline("zztouch marker")
        self.z.expect_exact("a always")
        self.runline("a")
        self.runline("zshart-config privacy revoke-all")
        self.assertNotIn("FLAG", self.runline("zshart-config privacy list"))
        self.assertNotIn("cancel", self.runline("zztouch marker"))
        self.runline("zshart-config privacy FLAG permanent")
        self.runline("zshart-grants revoke-all")
        self.assertIn("FLAG permanent", self.runline("zshart-config privacy list"))
        self.z.sendline("zztouch marker")
        self.z.expect_exact("n cancel")
        self.runline("n")
