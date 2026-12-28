# Somebody judges two versions blind

A person grades or compares two versions and must not know which is which, while several sessions work beside them and write to them all day. The page can be perfectly blind and a status message still gives it away. In three days of one such comparison six messages said too much, about half of them written out of merge notes, and one set of grades no longer counts as blind.

## Before anything runs

1. **Ask the judge first:** how many items, over how many days, and what they want to say about each. One plan was written twice because nobody had asked.
2. **Write the pass and fail bars before the first result,** with what counts as a tie, and what happens to an item that only one side can make.
3. **Write down and check:**
   - the unit that is compared, and what is not measured;
   - each side's limits (time, memory, tries), against what is really in use and not an old note;
   - which answer is shown if a side gives several, and how A and B are given out: by chance, for each item, by a program. One rule would have put one side always in the same place;
   - how a run can end: finished, out of time, cancelled, never started. Only the first is a result, and the others are counted by name. A cancelled run was once read as finished because its folder was there.
4. **Do a dry run on a copy** with made-up items, up to the page the judge will open.
5. **Let somebody from outside read the rules before they are locked.** One reader found four faults ten minutes before the lock.
6. **Lock:** a checksum of the rules (`shasum -a 256 <file>`), the time from the clock, and the exact version of both sides. A later change is a new lock with its reason, made before anybody has seen a result.

## While it runs

- **One session holds the key.** Everybody else sees labels only and counts failures by label. Only the session with the key opens a failure to find out why.
- **One list of what nobody may say** goes to every session that writes to the judge. It holds more than "A is the new one": which side is faster, bigger or fails more, a result for one side, a picture that only one side can make, any other page that shows one side's typical faults.
- **Check each message against that list before it goes out,** by a program where you can. Status messages and recaps are the usual leak.
- **Hold back other questions that would steer the judge** until the last page is locked. Tell them that something is being held back, and until when.

## When something slips

Say so at once, without repeating it. Mark that set "not blind", keep its grades, and never add them to the blind ones. Don't quietly run the set again: the judge remembers.

## Afterwards

Open the key only when the judge has locked the last page. Report every item: judged, tie, missing on one side, no result. Put the bars that were written beforehand beside the figures, and say what the round cannot show.

**Check:** the lock is older than the first result. A program can say for each item which side was A, and the split looks like chance. A search of every message to the judge since the lock finds none of the listed words. Finished, cancelled, out-of-time and never-started runs add up to the number planned.
