# Make the check fail before you trust it

A check that has only ever passed has not been shown to work. A passing test, a mechanism you can see in the source, a
clean scan and a shipped fix all look the same as their empty versions. So make the bad thing happen, once, and watch
the check turn red.

Read this when a guard or test passed the first time, when an agent says its findings are closed and you are about to
repeat that, when a scan came back clean, or when a cost problem is about to be called fixed.

## 1. Break the code path, not only the test data

A guard checked a field that the code fetched from GitHub. The code was changed and stopped asking for that field. The
test still passed, because its test data already carried the field. In production the guard would have protected nothing.

```
1. Delete the body of the guard          -> its own test must go red.
2. Keep the guard, break the code path   -> the same test must go red.
   (delete the call that fetches the data, drop the field from what the source returns, return nothing)
```

A guard that passes 1 and fails 2 watches the test data, not the system. Best is to plant the failure before you write
the guard: then you can't write one that is always green.

## 2. A finding is closed when the bad input was refused

An agent reported eleven audit findings closed. Every mechanism was there in the source, so "all eleven closed" was
passed on. A second lane then ran the bad inputs: **eight of the eleven were still open.**

| The finding says | Run this |
|---|---|
| "the destination is now checked" | a row whose bucket is `wrong-bucket` |
| "the proof belongs to this object" | another digest that is valid by itself |
| "cross-checking is enforced" | cross-checking cut down to one row |

All three were accepted. Searching the source answers "is this claim about the code true?". It does not answer "does
this guard stop the thing it names?". Let someone who did not write the fix run the bad inputs, and call a finding
without such a run **open**.

## 3. Measure every factor before you fix one

```
cost = runs × minutes per run × rate
```

One cost problem was explained three times, wrongly each time. Two fixes cut the minutes per run while the number of
runs was growing. The third assumed the runs were drafts; drafts were 5.2% of them. A fix on the wrong factor reads
exactly like a fix that worked, and the next bill is weeks away.

## 4. Look where the leak would be

A leak scan searched message bodies. The token was in a file name. List where the thing can travel (file name, path,
headers, body, log line, metadata), and say which of these the scan covers in the same sentence as "clean".

## Before you report

- A check that takes its expected values from the thing it checks proves nothing. Work them out again from the source.
- For each guard, name the failure you planted and say that you saw it turn red.
- A number carried over from a brief looks exactly like one you measured. Measure it again, or say that you didn't.
- Fixes affect each other. Run all the bad inputs again after the last fix, not once per fix.
- Keep the bad inputs. They are the regression tests.
