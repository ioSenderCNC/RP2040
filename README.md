## RP2040 Driver

A grblHAL driver for the Raspberry Pi Pico RP2040 processor on a [Pi Pico or Pi Pico W board](https://www.raspberrypi.org/products/raspberry-pi-pico/).

### Building the firmware

This is the ioSender build of the grblHAL driver. As it stands it builds the firmware for the RP23U5XBB board.

1. Set up your computer. Paste one line. It gets the source into the folder `RP2040` in your home folder, and installs Git, VS Code with its extensions, the compiler and everything else the build needs.

   Windows, in a Command Prompt or PowerShell window:

   ```
   powershell -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/ioSenderCNC/RP2040/HEAD/setup.ps1 | iex"
   ```

   macOS, Linux and Raspberry Pi (64-bit system), in a terminal:

   ```
   curl -fsSL https://raw.githubusercontent.com/ioSenderCNC/RP2040/HEAD/setup.sh | sh
   ```

2. Build. Open the folder in VS Code and press Ctrl+Shift+B (Cmd+Shift+B on a Mac), or run this in the folder:

   | | |
   |---|---|
   | Windows | `powershell -ExecutionPolicy Bypass -File build.ps1` |
   | macOS, Linux | `./build.sh` |

   It shows where the firmware is when it is done: `build/grblHAL.uf2`, unless you chose another machine.

3. Install it: hold the BOOTSEL button while you plug in the board, then copy the file onto the drive that appears. A board already running this firmware can be updated from ioSender instead, in Machine Setup.

Paste the line again whenever you like: it updates the source and fetches only the tools that are missing or out of date.

If you would rather clone it yourself, anywhere you like, run the setup script in the clone: `powershell -ExecutionPolicy Bypass -File setup.ps1` on Windows, `./setup.sh` elsewhere.

### Choosing the board and the options

Everything about a machine is in one file, `machines/<name>.ini`. The one that comes with the source, `cncbuild.ini`, is the ioSender project's own router with an RP23U5XBB board. To make one for your machine (on macOS and Linux start each line with `./build.sh`):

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
