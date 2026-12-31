"""Interactive canary with disposable files, isolated preferences and exact approvals."""

import sys
import tempfile
from pathlib import Path

import pexpect


def check(plugin, socket, python):
    with tempfile.TemporaryDirectory() as home:
        root = Path(home)
        source = root / "frost.log"
        source.write_text("one two\nthree\n")
        (root / "birch.log").write_bytes(source.read_bytes())
        (root / "雪 山.log").write_bytes(source.read_bytes())
        env = {
            "HOME": home,
            "ZDOTDIR": home,
            "PATH": "/usr/bin:/bin",
            "TERM": "dumb",
            "LANG": "en_US.UTF-8",
            "PS1": "CANARY> ",
            "GPU_PYTHON": python,
            "ZSHART_PROVIDER": "gpupipeline",
            "ZSHART_SOCKET": socket,
            "ZSHART_MODEL": "slot-v1",
            "ZSHART_INTENTS": "auto",
            "ZSHART_HISTORY_DEPTH": "0",
        }
        with pexpect.spawn(
            "/bin/zsh",
            ["-if"],
            env=env,
            cwd=home,
            echo=False,
            timeout=35,
            encoding="utf8",
        ) as z:
            z.expect_exact("CANARY> ")

            def run(line, answer="n", expected=None):
                z.sendline(line)
                response = ""
                while True:
                    i = z.expect_exact(["CANARY> ", "n cancel", pexpect.TIMEOUT])
                    response += z.before
                    if i == 0:
                        break
                    if i == 2:
                        raise AssertionError(response)
                    if answer == "y" and (
                        not expected
                        or not z.before.endswith(f"Run {expected}? [y once / ")
                    ):
                        raise AssertionError(response)
                    z.sendline(answer)
                print(line, repr(response), flush=True)
                assert "Traceback" not in response
                return response

            import shlex

            run("unsetopt zle promptsp; source " + shlex.quote(plugin))
            assert "slot-v1" in run("zshart-config status")
            run("export ZSHART_SUGGESTIONS=on")
            for query in [
                "count up the words from '雪 山.log'",
                "delete only the document frost.log",
                "never remove the document frost.log",
                "send a copy of frost.log to a printer",
                "read @0",
            ]:
                output = run("zshart-ask " + query)
                if query.startswith("count"):
                    assert "wc -w '雪 山.log'" in output
                elif query.startswith("delete"):
                    assert "suggestion only: /bin/rm frost.log" in output
                else:
                    assert "suggestion only:" not in output and "zshart:" in output
            run("export ZSHART_SUGGESTIONS=off")
            assert "Run /bin/rm frost.log?" in run(
                "zshart-ask delete only the document frost.log"
            )
            assert source.read_text() == "one two\nthree\n"
            assert "3 birch.log" in run(
                "count up the words from birch.log", "y", "/usr/bin/wc -w birch.log"
            )
            run(
                "zshart-ask copy the original file frost.log to the destination 'frost archive.log'",
                "y",
                "/bin/cp -n frost.log 'frost archive.log'",
            )
            assert (root / "frost archive.log").read_bytes() == source.read_bytes()
            run("export ZSHART_HISTORY_DEPTH=5 ZSHART_SUGGESTIONS=on")
            run("pwd")
            assert "wc -w" in run("zshart-ask count up the words from birch.log")
            run("export ZSHART_MODEL=v3")
            assert "'v3'" in run("zshart-config status")
            assert "pwd" in run("zshart-ask print working directory")
            run("export ZSHART_MODEL=slot-v1")
            assert "wc -w" in run("zshart-ask count up the words from birch.log")
            print("PASS")


if __name__ == "__main__":
    check(*sys.argv[1:])
