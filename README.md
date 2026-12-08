 A simple keyd map
 + F1       -> Left mouse button (down while held, up on release; tap = click)
 + F2       -> Right mouse button (down while held, up on release; tap = click)
 + F3       -> scroll down (repeats while held)
 + F4       -> scroll up (repeats while held)
 + shift+F3 -> scroll right (repeats while held)
 + shift+F4 -> scroll left (repeats while held)

 Mouse events are injected via evdev (/dev/uinput), no xdotool.

 Why keyd ? Its a keyboard daemon at kernel level.
 When you press a key, keyd consume it before your application.
 Using `xbindkeys` is simpler but in certain case you have to remove keyboard shortcut in your application.
