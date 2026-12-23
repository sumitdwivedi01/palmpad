import random

from palmpad.clock import ClockMapper

MS = 1_000_000


def deliver(delays_ms, interval_ms=8, start=10**12):
    """Frames made at a steady pace, each arriving after its own delay."""
    clock, arrival, stamps, arrivals = ClockMapper(), 0, [], []
    for i, delay in enumerate(delays_ms):
        sent = i * interval_ms
        arrival = max(arrival, start + round((sent + delay) * MS))  # TCP keeps order
        stamps.append(clock.map(sent * 10, arrival))
        arrivals.append(arrival)
    return stamps, arrivals


def gaps(times):
    return [(b - a) / MS for a, b in zip(times, times[1:])]


def test_bursts_are_spread_back_out():
    rng = random.Random(1)
    delays = [2] * 20 + [2 + rng.choice([0, 0, 0, 30]) for _ in range(300)]
    stamps, arrivals = deliver(delays)
    assert min(gaps(arrivals)) < 0.1, "the test should contain bursts"
    assert all(abs(g - 8) < 0.01 for g in gaps(stamps)[20:])


def test_never_in_the_future_or_backwards():
    rng = random.Random(2)
    stamps, arrivals = deliver([rng.uniform(1, 80) for _ in range(3000)])
    assert all(s <= a for s, a in zip(stamps, arrivals))
    assert all(g >= 0 for g in gaps(stamps))


def test_follows_clock_drift():
    clock, start = ClockMapper(), 10**12
    for i in range(60_000):  # 8 minutes at 125 Hz, phone clock 100 ppm slow
        now = start + round(i * 8 * MS * 1.0001) + 2 * MS
        stamp = clock.map(i * 80, now)
    assert 0 <= now - stamp < 3 * MS


def test_counter_wrap():
    clock = ClockMapper()
    first = clock.map(2**32 - 40, 10**12)
    second = clock.map(40, 10**12 + 8 * MS)
    assert second - first == 8 * MS
