
start_at = time.monotonic() + delay
due = [ev for ev in kept
       if ev.type != RT.NONE and now >= en.start_at]
