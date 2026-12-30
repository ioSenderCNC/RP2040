## RP2040 Driver

A grblHAL driver for the Raspberry Pi Pico RP2040 processor on a [Pi Pico or Pi Pico W board](https://www.raspberrypi.org/products/raspberry-pi-pico/).

### Building the firmware

This is the ioSender build of the grblHAL driver. As it stands it builds the firmware for the RP23U5XBB board.

1. Get the source with [Git](https://git-scm.com/downloads):

   ```
   git clone https://github.com/ioSenderV2/RP2040.git
   cd RP2040
   ```

2. Set up your computer. This installs VS Code with its extensions, the compiler, and everything else the build needs:

   | | |
   |---|---|
   | Windows | `powershell -ExecutionPolicy Bypass -File setup.ps1` |
   | macOS, Linux | `pwsh ./setup.ps1` (first install [PowerShell](https://learn.microsoft.com/powershell/scripting/install/installing-powershell)) |

3. Build, with the same command and `build.ps1` in place of `setup.ps1`, or open the folder in VS Code and press Ctrl+Shift+B (Cmd+Shift+B on a Mac). It shows where the firmware is when it is done: `build/grblHAL.uf2`, unless you chose another machine.

4. Install it: hold the BOOTSEL button while you plug in the board, then copy the file onto the drive that appears. A board already running this firmware can be updated from ioSender instead, in Machine Setup.

Run `setup.ps1` again whenever you like, for example after a `git pull`. It fetches only what is missing or out of date.

### Choosing the board and the options

Everything about a machine is in one file, `machines/<name>.ini`. The one that comes with the source, `cncbuild.ini`, is the ioSender project's own router with an RP23U5XBB board. To make one for your machine (on macOS and Linux start each line with `pwsh ./build.ps1`):

```
powershell -ExecutionPolicy Bypass -File build.ps1 -Boards
powershell -ExecutionPolicy Bypass -File build.ps1 -New mymachine -Board "PicoCNC"
```

The first lists the boards. The second writes `machines/mymachine.ini` with every option that board has, each with a line about what it does. Take the `#` off the ones you want, then:

```
powershell -ExecutionPolicy Bypass -File build.ps1 -Machine mymachine
```

The build stops with the line number if an option is misspelt, the board cannot do it, or it needs another option. It remembers the machine, so from then on `build.ps1` by itself, or Ctrl+Shift+B, builds that one. The firmware goes in `build-mymachine/grblHAL.uf2`.

Updates offered in ioSender are built from `cncbuild.ini`. On any other machine, build your own update instead of installing one from there. ioSender refuses firmware for a different controller board, but it cannot tell two machines with the same board apart.

> [!NOTE]
> The RP2350B_5X board uses a RP2350B processor, to build the firmware with Visual Studio Code choose the _pimoroni_pga2350_ board.
For other boards choose the _pico_, _pico\_w_, _pico2_ or _pico2\_w_ board that matches the processor or Pico board used.  
The board is selected in the lower right corner of the UI.

---
2025-12-31
