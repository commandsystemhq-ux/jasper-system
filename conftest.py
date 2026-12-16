# Repo-root pytest configuration.
#
# jasper_core/test_voice_lock.py is a STANDALONE live-server integration script:
# it spawns its own API server, drives it over HTTP, and calls sys.exit() at
# module level. Importing it under pytest crashes collection (INTERNALERROR),
# so it is excluded here. Run it directly instead:
#
#     .venv/bin/python jasper_core/test_voice_lock.py
#
collect_ignore = ["jasper_core/test_voice_lock.py"]
