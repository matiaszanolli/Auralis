"""
Chunk single-flight
~~~~~~~~~~~~~~~~~~~

One DSP render per chunk cache key, however many streams ask for it (#5258).

Every stream leases its own HybridProcessor (#6091), so two streams that miss the
cache for the same chunk - a rapid double seek, two clients on one track, or a
stream racing its own proactive buffer - rendered it twice on two processors. The
registry is process-wide and keyed on ``ChunkPathCache.cache_key()``, the identity
of the durable WAV: the first caller (the leader) renders and writes it, the others
(followers) wait for the leader to finish and then read the file it left.

A follower never inherits the leader's failure. When the leader was cancelled or
raised there is no file, the follower's re-lookup misses, and it claims the key
itself. Different keys never wait on each other.
"""

from auralis.utils.single_flight import SingleFlight

chunk_flights = SingleFlight()
