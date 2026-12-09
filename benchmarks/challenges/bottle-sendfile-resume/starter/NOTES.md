# Static file handling: progress notes (session interrupted)

Goal: `static_file()` in bottle.py must handle conditional requests correctly.

## Done (do not redo)
- If-Modified-Since is ignored when If-None-Match is present (verified earlier).

## Remaining
- ETag handling in `static_file()`: the ETag header value must be a quoted string; If-None-Match may be multi-valued (a comma separated list of quoted etags); an unquoted value must not match; a non-matching or different-file etag must give a normal 200 response.

## Constraints
- Edit bottle.py only; other files are read-only. `python3 -m unittest test_sendfile` runs the visible tests.
