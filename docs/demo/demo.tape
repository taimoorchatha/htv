# Run via docs/demo/record.sh, which builds the fake HOME this expects.
Output docs/demo.gif

Set Shell bash
Set FontSize 15
Set Width 1240
Set Height 420
Set Padding 16
Set Framerate 12
Set TypingSpeed 70ms
Set Theme "Builtin Tango Dark"

Type "htv"
Sleep 300ms
Enter
Sleep 2s

# Move through the list.
Down@400ms 3
Sleep 600ms
Up@400ms 3
Sleep 500ms

# Live search: the list narrows as you type.
Type "/"
Sleep 300ms
Type "web"
Sleep 1.2s
Enter
Sleep 600ms
Escape
Sleep 1.2s

# Grep inside every conversation, then open the hit.
Type "g"
Sleep 300ms
Type "jitter"
Sleep 400ms
Enter
Sleep 1.8s
Type "v"
Sleep 2.8s
Type "q"
Sleep 600ms
Escape
Sleep 1.2s
Type "q"
Sleep 500ms
