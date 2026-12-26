"""load() must hold little, and must not decide anything.

The gate runs before every ship action, and several can start at the same moment.
Before 2.1.1 each run held the whole transcript in memory, every line twice (the text
and the unpacked row): over 1 GB for a transcript of a few hundred MB, times the
number of runs. It now keeps only what the detector reads.

Two properties, tested separately because either one alone is easy to fake. A reader
that keeps nothing is small, and one that keeps everything is right.

  small       a 200 MB transcript peaks under 80 MB, and no long text is still held
  unchanged   on generated transcripts full of odd shapes, every reading and both
              hooks' output equal those of the old reader, kept below word for word
"""
import collections
import copy
import itertools
import json
import pathlib
import random
import subprocess
import sys
import tracemalloc

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import make_fixtures
import resume_gate as rg

FIX = pathlib.Path(__file__).parent / "fixtures"
MB = 1024 * 1024
KILLED = rg.PREFIX + ": you have hit your limit.\n\n" + rg.NEEDLE + " so far:\n"


def _load_everything(path):
    """The reader load() replaced, word for word. The yardstick, never shipped."""
    entries = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                entries.append((line, json.loads(line)))
            except ValueError:
                entries.append((line, None))
    return entries


def _agent(tool_use_id, description, prompt="", name="Agent"):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": tool_use_id, "name": name,
         "input": {"description": description, "prompt": prompt}}]}}


def _result(tool_use_id, content):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": tool_use_id, "content": content}]}}


def _notice(tool_use_id, status, tail=""):
    return ("<task-notification>\n<tool-use-id>%s</tool-use-id>\n<status>%s</status>\n"
            "<summary>%s</summary>\n</task-notification>" % (tool_use_id, status, tail))


def _queue(content, operation="enqueue"):
    return {"type": "queue-operation", "operation": operation, "content": content}


# ---------------------------------------------------------------- small

# Runs the hook the way the harness does, then reports its own peak. On Linux a
# child's ru_maxrss starts at its PARENT's peak, so VmHWM is read there instead:
# otherwise the number would say how big pytest is.
CHILD = """
import json, resource, runpy, sys
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as stop:
    code = stop.code
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
if sys.platform != "darwin":
    peak *= 1024
    for line in open("/proc/self/status"):
        if line.startswith("VmHWM:"):
            peak = int(line.split()[1]) * 1024
sys.stderr.write("\\n" + json.dumps({"code": code, "peak": peak}))
"""


def _big_transcript(path, size):
    """`size` bytes of ordinary rows after one killed subagent, in the first two rows."""
    filler = "words and more words, " * 4500
    block = "".join(json.dumps(row) + "\n" for row in [
        {"type": "user", "message": {"content": filler}},
        _agent("toolu_other", "Another job", prompt=filler),
        _result("toolu_read", [{"type": "text", "text": filler}] * 4),
        _result("toolu_other", [{"type": "text", "text": filler + rg.NEEDLE}]),
        _queue(_notice("toolu_other", "completed", tail=filler)),
    ] + [{"type": "assistant", "message": {"content": [{"type": "text", "text": "x" * 500}]}}] * 200)
    block += '{"type": "user", "message": "a broken line ' + filler + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        for row in (_agent("toolu_killed", "Fix the summary page"), _result("toolu_killed", KILLED)):
            fh.write(make_fixtures.escape_needle(json.dumps(row)) + "\n")
        for _ in range(size // len(block) + 1):
            fh.write(block)


def test_a_200_mb_transcript_peaks_under_80_mb_and_still_asks(tmp_path):
    """The decision is asserted too: a gate that read nothing would be small as well."""
    transcript = tmp_path / "big.jsonl"
    _big_transcript(transcript, 200 * MB)
    try:
        assert transcript.stat().st_size >= 200 * MB
        run = subprocess.run(
            [sys.executable, "-c", CHILD, str(pathlib.Path(rg.__file__).resolve()), "pre-tool-use"],
            input=json.dumps({"transcript_path": str(transcript), "tool_name": "Bash",
                              "tool_input": {"command": "git push origin HEAD"}}),
            capture_output=True, text=True, timeout=300)
    finally:
        transcript.unlink()  # pytest keeps tmp_path; 200 MB a run adds up
    report = json.loads(run.stderr.splitlines()[-1])
    assert report["code"] == 0, run.stderr
    reason = json.loads(run.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert "outstanding: Fix the summary page. " in reason
    assert report["peak"] < 80 * MB, "peak was %d MB" % (report["peak"] // MB)


LONG = "a long passage, " * 4000
LONG_ROWS = {
    "ordinary text": {"type": "user", "message": {"content": LONG}},
    "a subagent's prompt": _agent("toolu_1", "Short name", prompt=LONG),
    "a tool result": _result("toolu_1", LONG),
    "a killed subagent's report": _result("toolu_1", KILLED + LONG),
    "a report that quotes the notice": _result("toolu_1", [{"type": "text", "text": LONG + KILLED}]),
    "a notification": _queue(_notice("toolu_1", "failed", tail=LONG)),
    "a queued message quoting a notification": _queue(LONG + _notice("toolu_1", "failed")),
    "text around a mark": {"type": "user", "content": LONG + rg.encode_mark(["An item"]) + "\n" + LONG},
}


@pytest.mark.parametrize("what", sorted(LONG_ROWS))
def test_no_long_text_is_still_held_after_reading(tmp_path, what):
    """Kind by kind, because the 80 MB ceiling alone would hide one kind being kept."""
    line = json.dumps(LONG_ROWS[what]) + "\n"
    path = tmp_path / "long.jsonl"
    path.write_text(line * 30, encoding="utf-8")
    tracemalloc.start()
    try:
        entries = rg.load(path)
        held = tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()
    assert len(entries) == 30
    assert held < len(line), "%d KB still held for 30 lines of %d KB" % (held // 1024, len(line) // 1024)


# ------------------------------------------------------------ unchanged

def _attempt(function, *args):
    try:
        return repr(function(*args))
    except Exception as exc:
        return "raised " + type(exc).__name__


def _readings(load, path):
    """Everything the hooks derive from a transcript, over ALL rows and not only the
    window, so a difference shows even where it would not change this one decision."""
    entries = load(path)
    agents = _attempt(lambda: list(rg.agent_calls(entries).items()))
    signatures = [_attempt(lambda s=s: s(entries, rg.agent_calls(entries)))
                  for s in (rg.signature_a, rg.signature_b)]
    return [len(entries), agents] + signatures + [
        _attempt(f, entries) for f in (rg._marks, rg.read_last_mark, rg.detect)]


def _hooks(path):
    return [rg.run_pre_tool_use({"transcript_path": str(path), "tool_name": "Artifact"}),
            rg.run_session_start({"transcript_path": str(path), "source": "resume"})]


def _assert_same(path, monkeypatch):
    """The two readers agree on this file. Returns the hooks' output."""
    monkeypatch.setattr(rg, "uncommitted_summary", lambda cwd: [])
    assert _readings(rg.load, path) == _readings(_load_everything, path)
    now = _hooks(path)
    with monkeypatch.context() as old:
        old.setattr(rg, "load", _load_everything)
        assert now == _hooks(path)
    return now


def _keys(value):
    """Every (dict, key) pair inside a row, at any depth."""
    if isinstance(value, dict):
        for key in value:
            yield value, key
            for pair in _keys(value[key]):
                yield pair
    elif isinstance(value, list):
        for part in value:
            for pair in _keys(part):
                yield pair


def _without(rows, numbers):
    """A copy of `rows` with the keys at these positions, counted through _keys, left out."""
    rows = copy.deepcopy(rows)
    for holder, key in [pair for n, pair in enumerate(_keys(rows)) if n in numbers]:
        del holder[key]
    return rows


def _odd_line(pick):
    """One transcript line. Mostly shapes the detector cares about, bent in some way."""
    tid = pick(["t1", "t2", "t1", "t2", "t3"] * 8 + [None, 7, ["t1"], {"id": "t1"}])
    text = pick([KILLED, "\n  " + KILLED, " \u00a0" + KILLED, "Review. " + KILLED, rg.PREFIX, rg.NEEDLE,
                 rg.PREFIX[:-1] + "\n" + rg.NEEDLE, "done", ""])
    before, word, after = text.partition(" recovered")
    status = pick(["completed", "failed", "killed", ""])
    notice = pick([
        _notice(tid, status), "\n " + _notice(tid, status), "What is this? " + _notice(tid, status),
        _notice(tid, status) + _notice("t3", "completed"), "<task-notification><tool-use-id>t2</tool-use-id>",
        "<task-notification>no id<status>failed</status>", "<status>failed</status>" + _notice(tid, "completed"),
        "<tool-use-id>t1</tool-use-id><task-notification>", "a queued message", "", None, ["not text"]])
    items = pick([[], [], ["Fix the page"], ["Fix the page", "Two\nlines \u00e9"], ["a \x1f b"]])
    mark = rg.encode_mark(items)
    row = pick([
        _agent(tid, pick(["Fix the page", "Check links", "", None, 5, "Two\nlines \U0001f600", "\ud800"]),
               name=pick(["Agent", "Agent", "Task", "Read", None, ["Agent"]])),
        _agent(tid, "Fix the page"),
        {"message": {"content": [{"type": "tool_use", "id": tid, "name": "Agent", "input": pick([None, "text", [1]])}]}},
        _result(tid, text), _result(tid, text),
        # The notice split over two parts: it is whole again once they are joined.
        _result(tid, [{"text": before}, "bare", {"text": (word + after)[1:]}, None]),
        _result(tid, [{"text": "first"}, {"text": text}]),
        _result(tid, pick([None, 3, {"text": text}, [{"text": None}], [{"text": KILLED}, {"text": 4}]])),
        _queue(notice), _queue(_notice(tid, status)), _queue(_notice(tid, status)),
        _queue(_notice(tid, status), pick(["remove", "dequeue", None, ["enqueue"]])),
        dict(_queue(notice), message=_result(tid, text)["message"]),
        dict(_result(tid, text), type="queue-operation"),
        {"type": "user", "content": "Before.\n" + mark + "\nAfter."},
        {"type": "user", "content": rg.encode_mark(["Older item"]) + "\n" + mark},
        {"type": "user", "content": rg.MARK_PREFIX + pick([
            " outstanding=1 payload=A", " outstanding=1 payload=//4=", " outstanding=2 payload=" + mark[-8:],
            " outstanding= payload=", " outstanding=\u0661 payload=QQ==", " outstanding=" + "9" * 5000 + " payload="])},
        {"type": "user", "message": pick(["text", None, [], {"content": "text"}, {"content": [None, "text", []]}])},
        pick([[], 3, None, "text", [KILLED, mark], {}]),
    ])
    for _ in range(pick([0, 0, 0, 1, 1, 2])):  # a missing key is not the same as a None
        count = len(list(_keys(row)))
        row = _without(row, {pick(range(count))}) if count else row
    line = json.dumps(row, ensure_ascii=pick([True, False]) or "\\ud800" in json.dumps(row))
    line = pick([str, str, str, make_fixtures.escape_needle, lambda s: s.replace("<", "\\u003c"),
                 lambda s: s.replace("tool_", "\\u0074ool_")])(line)
    data = line.encode("utf-8")
    cut = pick(range(len(data) + 1))
    return pick([data] * 12 + [data[:cut], data[:cut] + b"\r" + data[cut:], data[:cut] + b"\xff" + data[cut:],
                               data + b"\r", b"", b" \t"])


def test_every_reading_equals_the_old_readers_on_generated_transcripts(tmp_path, monkeypatch):
    path = tmp_path / "odd.jsonl"
    seen = collections.Counter()
    for seed in range(2500):
        rng = random.Random(seed)
        lines = [_odd_line(rng.choice) for _ in range(rng.randint(1, 14))]
        path.write_bytes(b"\n".join(lines) + rng.choice([b"\n", b""]))
        try:
            (code, out, _), (start_code, start_out, _) = _assert_same(path, monkeypatch)
        except AssertionError as exc:
            raise AssertionError("seed %d: %s" % (seed, exc))
        seen["gate " + ("blocks" if code else "asks" if out else "allows")] += 1
        context = start_out and json.loads(start_out)["hookSpecificOutput"]["additionalContext"]
        seen["resume " + ("fails" if start_code else "is silent" if not context
                          else "clears" if context == rg.encode_mark([]) else "warns")] += 1
    # Two readers that both always say nothing would agree as well.
    for outcome in ("gate blocks", "gate asks", "gate allows",
                    "resume fails", "resume is silent", "resume clears", "resume warns"):
        assert seen[outcome] >= 30, "the generator hardly ever reaches %r: %s" % (outcome, dict(seen))


def test_leaving_out_any_one_or_two_keys_changes_nothing(tmp_path, monkeypatch):
    """Absent and None are different: signature_a reads tool_use_id with [...], so a
    result without one, beside a call without an id, is a KeyError and blocks. A
    reader that writes the key as None turns that block into a question."""
    rows = [_agent("t1", "Fix the page"), _result("t1", KILLED), _queue(_notice("t1", "failed"))]
    path = tmp_path / "missing.jsonl"
    seen = collections.Counter()
    numbers = range(len(list(_keys(rows))))
    for left_out in itertools.chain(itertools.combinations(numbers, 1), itertools.combinations(numbers, 2)):
        path.write_text("".join(json.dumps(row) + "\n" for row in _without(rows, left_out)), encoding="utf-8")
        code, out, err = _assert_same(path, monkeypatch)[0]
        seen["KeyError" if "KeyError" in err else "asks" if out else "allows"] += 1
    assert seen["KeyError"] and seen["asks"] and seen["allows"], dict(seen)


def test_a_queue_row_that_neither_adds_nor_removes_still_sets_the_status(tmp_path, monkeypatch):
    """It counts for nothing in the balance, but the last status wins whatever the operation."""
    path = tmp_path / "dequeue.jsonl"
    for last, said in (("failed", "asks"), ("completed", "allows")):
        first = "completed" if last == "failed" else "failed"
        path.write_text("".join(json.dumps(row) + "\n" for row in [
            _agent("t1", "Fix the page"), _queue(_notice("t1", first)),
            _queue(_notice("t1", last), "dequeue")]), encoding="utf-8")
        out = _assert_same(path, monkeypatch)[0][1]
        assert ("asks" if out else "allows") == said


@pytest.mark.parametrize("name", ["incident", "clean", "discussion", "malformed"])
def test_every_reading_equals_the_old_readers_on_the_fixtures(name, monkeypatch):
    _assert_same(FIX / (name + ".jsonl"), monkeypatch)


def test_a_transcript_cut_off_at_any_byte_of_its_last_rows_reads_the_same(tmp_path, monkeypatch):
    """The file is being written while the gate reads it, so the last line can be half
    there. A mark counts as soon as its text is there, even in a line that is not JSON yet."""
    path = tmp_path / "growing.jsonl"
    head = (FIX / "incident.jsonl").read_bytes()
    tail = "".join(json.dumps(row) + "\n" for row in [
        {"type": "user", "content": "Before. " + rg.encode_mark(["Fix the page"]) + " After."},
        _queue(_notice("toolu_1", "failed"))]).encode("utf-8")
    decisions = set()
    for cut in range(len(tail) + 1):
        path.write_bytes(head + tail[:cut])
        decisions.add(_assert_same(path, monkeypatch)[0])
    asked = " ".join(out for _, out, _ in decisions)
    assert "outstanding: Fix three disclosure defects, " in asked, "never cut before the mark"
    assert "outstanding: Fix the page. " in asked, "never cut after the mark"


def test_a_line_nested_too_deeply_to_unpack_still_blocks(tmp_path, monkeypatch):
    """json raises RecursionError here, which is not a ValueError: today that is exit 2."""
    path = tmp_path / "deep.jsonl"
    path.write_text("[" * 200000 + "\n", encoding="utf-8")
    with pytest.raises(RecursionError):
        _load_everything(path)
    code, out, err = rg.run_pre_tool_use({"transcript_path": str(path), "tool_name": "Artifact"})
    assert (code, out) == (2, "") and "RecursionError" in err
