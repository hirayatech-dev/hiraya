"""The wake phrase: cutting the open microphone into sentences, and checking whether one
starts with a wake phrase. Standard library only; listen.py does the recording."""
import collections
import difflib
import re


def match(text, phrases, threshold):
    """Does text START with a wake phrase? Returns (matched, score, phrase, the rest of text).
    Every word of the phrase must be close enough on its own, so "hey Maria" does not pass
    just because "hey" is right. score is that of the weakest word (1.0 = exact)."""
    words = list(re.finditer(r"[\w']+", text))
    best = (False, 0.0, "", "")
    best_length = 0
    for phrase in phrases:
        wanted = re.findall(r"[\w']+", phrase.lower())
        if not wanted or len(wanted) > len(words):
            continue
        score = min(difflib.SequenceMatcher(None, w, m.group().lower()).ratio()
                    for w, m in zip(wanted, words))
        ok = score >= threshold
        # a match beats a miss; among matches the longest phrase wins (more of it is stripped)
        if (ok, len(wanted) if ok else 0, score) > (best[0], best_length, best[1]):
            rest = text[words[len(wanted) - 1].end():].lstrip(" ,.!?;:-") if ok else ""
            best = (ok, score, phrase, rest)
            best_length = len(wanted) if ok else 0
    return best


class Splitter:
    """Feed it the microphone block by block; it hands back a sentence after a pause."""

    def __init__(self, block_seconds, level, silence, max_seconds, short_silence=0):
        self.level = level              # quieter than this is never speech
        self.quiet_blocks = max(1, round(silence / block_seconds))
        self.short_blocks = round(short_silence / block_seconds)
        self.max_blocks = max(1, round(max_seconds / block_seconds))
        # kept from before the sound got loud, so the start of "Hiraya" is not clipped
        self.before = collections.deque(maxlen=max(1, round(0.4 / block_seconds)))
        self.noise = 0.0                # how loud the room is, learned while nobody talks
        self.reset()

    def reset(self):
        self.blocks, self.quiet = [], 0
        self.checked = False            # the caller has looked at this sentence already
        self.before.clear()

    def threshold(self):
        return max(self.level, self.noise * 3)

    def short_pause(self):
        """True at the block where a pause reaches short_silence, so the caller can look early."""
        return bool(self.blocks) and not self.checked and self.quiet == self.short_blocks

    def add(self, block, loudness):
        """Returns the list of blocks of a finished sentence, or None."""
        loud = loudness >= self.threshold()
        if not self.blocks:
            if loud:
                self.blocks = [*self.before, block]
                self.before.clear()
            else:
                self.noise = 0.95 * self.noise + 0.05 * loudness
                self.before.append(block)
            return None
        self.blocks.append(block)
        self.quiet = 0 if loud else self.quiet + 1
        if self.quiet < self.quiet_blocks and len(self.blocks) < self.max_blocks:
            return None
        done = self.blocks
        self.reset()
        return done
