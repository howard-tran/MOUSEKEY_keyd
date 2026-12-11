"""
how to close property ?

This pseudo code logic applied for both mouse_click/ and mouse_full/
"""

def run(source, mouse):
    try:
        for line in source:
            pass
    finally:
        """
            cat ./reset.conf > /etc/keyd/default.conf
        """
        # Remove anyway, no check toggled_layers

        reset = getattr(mouse, "reset_keyd_layers", None)
        close = getattr(mouse, "close", None)
        if reset is not None: reset()
        if close is not None: close()
