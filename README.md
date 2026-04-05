### Check your video capture device:

```
v4l2-ctl --list-devices
```

You'll see something like:

```
USB Video Capture
  /dev/video0
```

Edit the `VIDEO_DEV="/dev/video0"` variable according to this output.

### Check your audio capture device:

```
arecord -l
```

You'll see something like:

```
card 2: MS210x [MS210x], device 0: USB Audio [USB Audio] Subdevices: 0/1 Subdevice #0: subdevice #0
```

In this scenario, `AUDIO_DEV = "hw:2,0"`, because you are using the card 2 and device 0.

### How to use:

Whenever the script is running, video fade-out/fade-in is the trigger for its record/stop and save sequence.

The script stars without recording (IDLE state). Whenever a full black frame is detected (fade-out) it will enter ARMED state, where the next fade-in will trigger the video recording (RECORDING state).
The next fade-out in RECORDING state will trigger a save file and go back to IDLE mode. To rearm the capture, it is needed to fade-in/fade-out againg.

This is implemented this way to avoid any hardware modifications on the VCR camera and still be able to use one of its buttons to generate new videos.
