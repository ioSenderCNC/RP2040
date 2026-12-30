#!/usr/bin/env python3
"""Turns a machine file (machines/<name>.ini) into what the build needs.

    machine.py generate <name> --out <folder>    check the file, write machine.h and machine.cmake
    machine.py new <name> --board <board>        write a machine file to start from
    machine.py boards                            list the boards

machine.h is included ahead of every source file, the grblHAL core's too, so an option always reaches
all the code that looks at it. machine.cmake holds the choices CMake makes itself.

Boards and what they can do come from driver.json. The options are the OPTIONS table below: to offer a
new one, add a line there. Needs only Python 3.8 and its standard library.
"""

import argparse
import difflib
import functools
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MACHINES = os.path.join(ROOT, 'machines')
AXES = 'XYZABCUV'

# Exit code of generate when the build folder was made for another processor board.
NEEDS_CLEAN = 3


class Problem(Exception):
    pass


class Opt:
    """One option.

    kind     flag (yes/no), choice, number, text, axes (letters) or per-axis (one number for each axis)
    symbol   the grblHAL name, or for CMake's own choices 'cmake:NAME'
    values   for a choice: word -> value
    default  what the firmware does when the option is not in the file
    cap      what the board must have, a name from driver.json
    needs    options that must be on as well; a tuple inside means one of them
    """

    def __init__(self, name, kind, symbol, help, values=None, default='no', example=None, cap=None, needs=()):
        self.name, self.kind, self.symbol, self.help = name, kind, symbol, help
        self.values, self.default, self.cap, self.needs = values, default, cap, needs
        self.example = example or ('yes' if kind == 'flag' else default)


FILES = ('sd-card', 'flash-files')

OPTIONS = [
    ('Axes and motors', [
        Opt('axes', 'number', 'N_AXIS', 'How many axes, 3 or more. A second motor on an axis is not an axis: see ganged.', default='3'),
        Opt('ganged', 'axes', '*_GANGED', 'Axes driven by two motors.', default='', example='Y'),
        Opt('auto-square', 'axes', '*_AUTO_SQUARE', 'Of those, the axes that square themselves when homing. Each motor needs its own limit switch.', default='', example='Y'),
        Opt('ganged-max-limit', 'axes', '*_GANGED_LIM_MAX', 'Ganged axes that use the second limit switch at the far end instead.', default='', example='Y'),
        Opt('steps-per-mm', 'per-axis', 'DEFAULT_*_STEPS_PER_MM', 'One number for each axis. These four are starting values: they apply to a new board or after a settings reset.', default='', example='250 250 250'),
        Opt('max-rate', 'per-axis', 'DEFAULT_*_MAX_RATE', 'mm/min', default='', example='500 500 500'),
        Opt('acceleration', 'per-axis', 'DEFAULT_*_ACCELERATION', 'mm/sec^2', default='', example='10 10 10'),
        Opt('max-travel', 'per-axis', 'DEFAULT_*_MAX_TRAVEL', 'mm', default='', example='200 200 200'),
        Opt('trinamic', 'choice', 'TRINAMIC_ENABLE', 'Trinamic motor drivers.', {'2130': 2130, '2209': 2209, '5160': 5160}, example='2209', cap='trinamic'),
        Opt('step-inject', 'flag', 'STEP_INJECT_ENABLE', 'Lets a plugin add steps while the machine moves.'),
    ]),
    ('Spindle', [
        Opt('spindle', 'text', 'SPINDLE*_ENABLE', 'PWM0, HUANYANG1, HUANYANG2, H100, GS20, YL620A, MODVFD, NOWFOREVER, ONOFF0 and others. Up to four, separated by spaces.', default='PWM0'),
        Opt('modbus', 'choice', 'MODBUS_ENABLE', 'For a VFD spindle: auto, or pin when the RS485 adapter needs a direction signal. On by itself for VFD spindles.', {'auto': 1, 'pin': 2}, example='pin', cap='serial_ports'),
        Opt('spindle-encoder', 'flag', 'SPINDLE_ENCODER_ENABLE', 'Spindle encoder, for threading and rigid tapping.', cap='spindle_sync'),
        Opt('spindle-offset', 'flag', 'SPINDLE_OFFSET', 'Moves by an offset when switching between laser and spindle.'),
    ]),
    ('Inputs', [
        Opt('probe', 'flag', 'PROBE_ENABLE', 'Probe input.', default='yes', example='no'),
        Opt('probe2', 'flag', 'PROBE2_ENABLE', 'A second probe input.'),
        Opt('toolsetter', 'flag', 'TOOLSETTER_ENABLE', 'A separate tool setter input.'),
        Opt('motor-fault', 'flag', 'MOTOR_FAULT_ENABLE', 'Alarm output of the motor drives.'),
        Opt('motor-warning', 'flag', 'MOTOR_WARNING_ENABLE', 'Warning output of the motor drives.'),
        Opt('safety-door', 'flag', 'SAFETY_DOOR_ENABLE', 'Safety door switch.', cap='safety_door'),
        Opt('probe-disconnect', 'flag', 'PROBE_DISCONNECT_ENABLE', 'Probe connected signal.'),
        Opt('stop-disable', 'flag', 'STOP_DISABLE_ENABLE', 'Optional stop switch.'),
        Opt('block-delete', 'flag', 'BLOCK_DELETE_ENABLE', 'Block delete switch.'),
        Opt('single-block', 'flag', 'SINGLE_BLOCK_ENABLE', 'Single block switch.'),
        Opt('limits-override', 'flag', 'LIMITS_OVERRIDE_ENABLE', 'Button that ignores the limit switches, to drive off one.'),
    ]),
    ('Files and macros', [
        Opt('sd-card', 'flag', 'SDCARD_ENABLE', 'SD card.', cap='sdcard'),
        Opt('flash-files', 'choice', 'LITTLEFS_ENABLE', "Keep files in the board's own memory: yes, or upload to let ioSender put its macros there as well.", {'yes': 1, 'upload': 2}, example='upload'),
        Opt('expressions', 'flag', 'NGC_EXPRESSIONS_ENABLE', "Parameters and expressions in G-code. ioSender's tool change macros need it."),
        Opt('rotation', 'flag', 'ROTATION_ENABLE', 'Rotated work coordinates (G10 L2 R). ioSender Setup uses it to follow stock that is not square.'),
    ]),
    ('Network', [
        Opt('network', 'choice', 'cmake:NETWORK', 'ethernet or wifi. Only one can be on.', {'ethernet': 'ethernet', 'wifi': 'wifi'}, example='ethernet'),
        Opt('ethernet-chip', 'choice', '_WIZCHIP_', 'The chip on the ethernet module: W5500 or W5100S.', {'w5500': 5500, 'w5100s': 5105}, default='W5100S', example='W5500', needs=('network',)),
        Opt('hostname', 'text', 'NETWORK_STA_HOSTNAME', 'Name on the network.', default='grblHAL', needs=('network',)),
        Opt('ip-mode', 'choice', 'NETWORK_STA_IPMODE', 'dhcp, static or auto.', {'static': 0, 'dhcp': 1, 'auto': 2}, default='dhcp', needs=('network',)),
        Opt('ip-address', 'text', 'NETWORK_STA_IP', 'For static.', default='192.168.5.1', needs=('network',)),
        Opt('gateway', 'text', 'NETWORK_STA_GATEWAY', 'For static.', default='192.168.5.1', needs=('network',)),
        Opt('netmask', 'text', 'NETWORK_STA_MASK', 'For static.', default='255.255.255.0', needs=('network',)),
        Opt('telnet', 'flag', 'TELNET_ENABLE', 'How ioSender connects. On when there is a network.', default='yes', example='no', needs=('network',)),
        Opt('websocket', 'flag', 'WEBSOCKET_ENABLE', 'On when there is a network.', default='yes', example='no', needs=('network',)),
        Opt('ftp', 'flag', 'FTP_ENABLE', 'File transfer. On when there is a network and an SD card.', default='yes', example='no', needs=('network', FILES)),
        Opt('mdns', 'flag', 'cmake:ADD_mDNS', 'Lets computers find the board by name.', needs=('network',)),
        Opt('mqtt', 'flag', 'cmake:ADD_MQTT', 'MQTT messages.', needs=('network',)),
        Opt('http', 'flag', 'HTTP_ENABLE', 'Web server.', needs=('network', FILES)),
        Opt('webdav', 'flag', 'WEBDAV_ENABLE', 'File transfer over the web server.', needs=('http',)),
        Opt('ssdp', 'flag', 'SSDP_ENABLE', 'Windows network discovery.', needs=('http',)),
        Opt('web-ui', 'choice', 'WEBUI_ENABLE', 'Built-in web page, version 2 or 3.', {'2': 2, '3': 3}, example='3', needs=('network',)),
        Opt('web-ui-login', 'flag', 'WEBUI_AUTH_ENABLE', 'Ask for a password.', needs=('web-ui',)),
        Opt('wifi-access-point', 'flag', 'WIFI_SOFTAP', 'The board makes its own WiFi network.', needs=('network',)),
    ]),
    ('Bluetooth', [
        Opt('bluetooth', 'choice', 'BLUETOOTH_ENABLE', 'pico for the radio on a Pico W, or hc-05 for a separate module.', {'pico': 1, 'hc-05': 2}, example='pico', cap='bluetooth'),
    ]),
    ('Pendants, displays and lights', [
        Opt('mpg', 'choice', 'MPG_ENABLE', 'MPG pendant on a serial port. It takes over with a pin or with a command.', {'pin': 1, 'command': 2}, example='command', cap='serial_ports'),
        Opt('keypad', 'choice', 'KEYPAD_ENABLE', 'Keypad on i2c or serial.', {'i2c': 1, 'serial': 2}, example='i2c'),
        Opt('display', 'choice', 'DISPLAY_ENABLE', 'i2c display, or leds on i2c.', {'i2c': 9, 'leds': 17}, example='i2c', cap='i2c'),
        Opt('rgb-leds', 'choice', 'RGB_LED_ENABLE', 'LED strips: settings, or command for M150 as well.', {'settings': 1, 'command': 2}, example='command', cap='rgb_out'),
    ]),
    ('Extras', [
        Opt('fans', 'flag', 'FANS_ENABLE', 'Fan control with M106 and M107.'),
        Opt('servo', 'flag', 'PWM_SERVO_ENABLE', 'Servo control with M280.'),
        Opt('bltouch', 'flag', 'BLTOUCH_ENABLE', 'BLTouch probe with M401 and M402.'),
        Opt('event-outputs', 'flag', 'EVENTOUT_ENABLE', 'Ties outputs to events such as spindle on.'),
        Opt('homing-pulloff', 'flag', 'HOMING_PULLOFF_ENABLE', 'A separate homing pull-off for each axis.'),
        Opt('feed-override', 'flag', 'FEED_OVERRIDE_ENABLE', 'Feed override from G-code with M220.'),
        Opt('odometer', 'flag', 'ODOMETER_ENABLE', 'Records distance travelled and spindle hours.'),
        Opt('plasma', 'flag', 'PLASMA_ENABLE', 'Plasma torch height control.'),
        Opt('laser-coolant', 'flag', 'LASER_COOLANT_ENABLE', 'Laser coolant monitoring.'),
        Opt('laser-overdrive', 'flag', 'LASER_OVD_ENABLE', 'M-code for laser overdrive.'),
        Opt('laser-clusters', 'flag', 'LB_CLUSTERS_ENABLE', 'LightBurn clusters.'),
        Opt('embroidery', 'flag', 'EMBROIDERY_ENABLE', 'Embroidery files.'),
        Opt('my-plugin', 'flag', 'cmake:AddMyPlugin', 'Builds your own my_plugin.c.'),
    ]),
    ('Extra chips', [
        Opt('eeprom', 'choice', 'EEPROM_ENABLE', 'Settings memory on i2c, by size in Kbit.', {'16': 16, '32': 32, '64': 64, '128': 128, '256': 256}, example='16', cap='eeprom'),
        Opt('fram', 'flag', 'EEPROM_IS_FRAM', 'That memory is FRAM.', cap='fram', needs=('eeprom',)),
        Opt('mcp3221', 'flag', 'MCP3221_ENABLE', 'Analog input on i2c.', cap='i2c'),
        Opt('mcp4725', 'flag', 'MCP4725_ENABLE', 'Analog output on i2c.', cap='i2c'),
        Opt('mcp23017', 'choice', 'MCP23017_ENABLE', '16 digital pins on i2c: mixed, outputs or inputs.', {'mixed': 1, 'outputs': 2, 'inputs': 3}, example='mixed', cap='i2c'),
        Opt('pca9654e', 'flag', 'PCA9654E_ENABLE', '8 digital outputs on i2c.', cap='i2c'),
    ]),
]

BY_NAME = {o.name: o for _, group in OPTIONS for o in group}
# Boards in driver.json that cannot be built from this source, and why.
NOT_HERE = {'BOARD_FLEXIHAL2350': 'needs the FlexGPIO plugin, which is not part of this source'}

BOARD_KEYS = ('board', 'processor-board')


# --- boards ----------------------------------------------------------------------------------------

class Board:
    def __init__(self, name, symbol, caps, symbols):
        self.name, self.symbol, self.caps = name, symbol, caps
        self.symbols = {k: v for k, v in symbols.items() if k not in ('RP_MCU', 'RP_BOARD')}
        # The boards that name no processor board but have an RP2350 carry the larger, 48 pin one.
        self.pico = symbols.get('RP_BOARD') or ('pimoroni_pga2350' if str(symbols.get('RP_MCU')) == '2350' else 'pico')

    def lacks(self, cap):
        # driver.json leaves out what nobody has checked. Only a plain 0 is a no, except for Trinamic
        # drivers, which are either soldered on or not there.
        value = self.caps.get(cap)
        return value is None if cap == 'trinamic' else value == 0


def plain(text):
    return re.sub(r'[^a-z0-9.]', '', text.lower().replace('w/', 'with'))


def load_boards():
    with open(os.path.join(ROOT, 'driver.json'), encoding='utf-8') as f:
        return [Board(b['name'], b['symbol'], b['caps'], b.get('symbols', {}))
                for b in json.load(f)['boards'] if b['symbol'] not in NOT_HERE]


def find_board(text):
    for symbol, why in NOT_HERE.items():
        if plain(text) in (plain(symbol), plain(symbol[6:])):
            raise Problem('the %s board %s' % (text, why))
    boards = load_boards()
    for b in boards:
        if plain(b.name) == plain(text):
            return b
    # A board that has a pin map but is not in driver.json, such as your own.
    if text.startswith('BOARD_'):
        with open(os.path.join(ROOT, 'driver.h'), encoding='utf-8') as f:
            if re.search(r'\b%s\b' % re.escape(text), f.read()):
                return Board(text, text, {}, {})
    near = difflib.get_close_matches(plain(text), [plain(b.name) for b in boards], 1, 0.5)
    hint = [b.name for b in boards if near and plain(b.name) == near[0]]
    raise Problem("there is no board called '%s'.%s" % (text, " Did you mean '%s'?" % hint[0] if hint else ' The boards command lists them.'))


# --- reading a machine file ------------------------------------------------------------------------

def read_file(path):
    """name -> (value, line number)"""
    found, problems = {}, []
    with open(path, encoding='utf-8-sig') as f:
        for n, line in enumerate(f, 1):
            line = re.split(r'(?:^|\s)[#;]', line, maxsplit=1)[0].strip()
            if not line or re.fullmatch(r'\[.*\]', line):
                continue
            name, eq, value = (s.strip() for s in line.partition('='))
            if not eq or not name:
                problems.append("line %d: '%s' is not of the form  name = value" % (n, line))
                continue
            if not name.isupper():
                name = name.lower()
            if name in found:
                problems.append('line %d: %s is set twice, first on line %d' % (n, name, found[name][1]))
            elif not value:
                problems.append('line %d: %s has no value' % (n, name))
            else:
                found[name] = (value, n)
    return found, problems


@functools.lru_cache(maxsize=None)
def known_symbols():
    """Every upper case word in the source, to catch a misspelt grblHAL name."""
    words = set()
    for folder, subs, files in os.walk(ROOT):
        subs[:] = [s for s in subs if not s.startswith(('.', 'build')) and s != 'machines']
        for name in files:
            if name.endswith(('.h', '.c')):
                with open(os.path.join(folder, name), encoding='utf-8', errors='replace') as f:
                    words.update(re.findall(r'\b[A-Z_][A-Z0-9_]{2,}\b', f.read()))
    return words


def yes_no(value):
    return {'yes': True, 'on': True, 'true': True, '1': True,
            'no': False, 'off': False, 'false': False, '0': False, 'none': False}.get(value.lower())


class Machine:
    def __init__(self, name, path):
        self.name = name
        self.problems = []
        self.defines = []      # (symbol, value) in the order written
        self.cmake = {'ADD_WIFI': False, 'ADD_ETHERNET': False, 'ADD_BLUETOOTH': False,
                      'ADD_mDNS': False, 'ADD_MQTT': False, 'AddMyPlugin': False}
        self.found, self.problems = read_file(path)
        self.board = None
        if 'board' not in self.found:
            self.problems.append('board is missing')
        else:
            try:
                self.board = find_board(self.found['board'][0])
            except Problem as e:
                self.fail('board', str(e))
        self.values = {}
        self.parse()
        if self.board:
            self.check()
        if not self.problems:
            self.emit()

    def fail(self, name, text):
        where = 'line %d: ' % self.found[name][1] if name in self.found else ''
        self.problems.append(where + text)

    def parse(self):
        raw = [n for n in self.found if n.isupper()]
        symbols = known_symbols() if raw else set()
        friendly = {}
        for o in BY_NAME.values():
            friendly[re.compile(re.escape(o.symbol).replace(r'\*', '[A-Z0-9]') + '$')] = o.name
        self.raw = []
        for name in raw:
            same = [f for rx, f in friendly.items() if rx.match(name)]
            if same:
                self.fail(name, 'use  %s  instead of %s' % (same[0], name))
            elif name.startswith('BOARD_'):
                self.fail(name, 'use  board = ...  instead of %s' % name)
            elif name in ('WIFI_ENABLE', 'ETHERNET_ENABLE'):
                self.fail(name, 'use  network  instead of %s' % name)
            elif name in ('MDNS_ENABLE', 'MQTT_ENABLE'):
                self.fail(name, 'use  %s  instead of %s' % (name.split('_')[0].lower(), name))
            elif name not in symbols:
                near = difflib.get_close_matches(name, symbols, 1, 0.8)
                self.fail(name, '%s is not in the firmware.%s' % (name, ' Did you mean %s?' % near[0] if near else ''))
            else:
                self.raw.append((name, self.found[name][0]))

        for name, (value, _) in self.found.items():
            if name.isupper() or name in BOARD_KEYS:
                continue
            o = BY_NAME.get(name)
            if not o:
                near = difflib.get_close_matches(name, BY_NAME, 1, 0.6)
                self.fail(name, "there is no option called '%s'.%s" % (name, " Did you mean '%s'?" % near[0] if near else ''))
                continue
            self.values[name] = self.value_of(o, value)

    def value_of(self, o, value):
        if o.kind == 'flag':
            v = yes_no(value)
            if v is None:
                self.fail(o.name, "%s is yes or no, not '%s'" % (o.name, value))
            return v
        if o.kind == 'choice':
            v = o.values.get(value.lower())
            if v is None and yes_no(value) is False:
                return False
            if v is None:
                self.fail(o.name, "%s is %s or no, not '%s'" % (o.name, ', '.join(o.values), value))
            return v
        if o.kind == 'number':
            if not value.isdigit():
                self.fail(o.name, "%s is a whole number, not '%s'" % (o.name, value))
                return None
            return int(value)
        if o.kind == 'axes':
            letters = re.sub(r'[\s,]', '', value.upper())
            if yes_no(value) is False:
                return ''
            if not re.fullmatch('[XYZ]+', letters) or len(set(letters)) != len(letters):
                self.fail(o.name, "%s is one or more of X, Y and Z, not '%s'" % (o.name, value))
                return ''
            return letters
        if o.kind == 'per-axis':
            numbers = re.split(r'[\s,]+', value)
            if not all(re.fullmatch(r'\d+(\.\d+)?', n) for n in numbers):
                self.fail(o.name, "%s is one number for each axis, not '%s'" % (o.name, value))
                return None
            return numbers
        return value

    def on(self, name):
        v = self.values.get(name)
        if v is None and name in BY_NAME and BY_NAME[name].default == 'yes' and name not in self.values:
            return all(self.on(n) if isinstance(n, str) else any(map(self.on, n)) for n in BY_NAME[name].needs)
        return bool(v)

    def check(self):
        v = self.values
        for name in v:
            o = BY_NAME[name]
            if v[name] in (None, False, '') or (o.kind == 'flag' and not v[name]):
                continue
            if o.cap and self.board.lacks(o.cap):
                self.fail(name, 'the %s board has no support for %s' % (self.board.name, name))
            for need in o.needs:
                options = (need,) if isinstance(need, str) else need
                if not any(map(self.on, options)):
                    self.fail(name, '%s also needs %s' % (name, ' or '.join(options)))

        axes = v.get('axes', 3)
        if axes is not None:
            if not 3 <= axes <= 8:
                self.fail('axes', 'axes is a number from 3 to 8')
            for name in ('steps-per-mm', 'max-rate', 'acceleration', 'max-travel'):
                if v.get(name) and len(v[name]) != axes:
                    self.fail(name, '%s has %d numbers for %d axes' % (name, len(v[name]), axes))
            ganged = set(v.get('ganged') or '') | set(v.get('auto-square') or '')
            motors = self.board.caps.get('axes')
            if motors and axes + len(ganged) > motors:
                self.fail('axes', '%d axes%s need %d motors; the %s board drives %d' % (
                    axes, ' with %s ganged' % ' and '.join(sorted(ganged)) if ganged else '', axes + len(ganged), self.board.name, motors))
            extra = set(v.get('ganged-max-limit') or '') - ganged
            if extra:
                self.fail('ganged-max-limit', '%s is not ganged' % ' and '.join(sorted(extra)))
            both = set(v.get('ganged-max-limit') or '') & set(v.get('auto-square') or '')
            if both:
                self.fail('ganged-max-limit', '%s squares itself with that switch, so it cannot be a far end limit as well' % ' and '.join(sorted(both)))

        net = v.get('network')
        if net == 'wifi' and self.board.lacks('wifi'):
            self.fail('network', 'the %s board has no WiFi' % self.board.name)
        if net == 'ethernet' and self.board.lacks('wiznet'):
            self.fail('network', 'the %s board has no ethernet' % self.board.name)
        fixed = self.board.caps.get('wiznet')
        if net == 'ethernet' and fixed == 5500 and v.get('ethernet-chip', 5500) != 5500:
            self.fail('ethernet-chip', 'the %s board has a W5500 chip' % self.board.name)
        if v.get('ethernet-chip') and net == 'wifi':
            self.fail('ethernet-chip', 'ethernet-chip is for  network = ethernet')
        if v.get('wifi-access-point') and net != 'wifi':
            self.fail('wifi-access-point', 'wifi-access-point is for  network = wifi')
        if v.get('keypad') == 1 and self.board.lacks('i2c'):
            self.fail('keypad', 'the %s board has no i2c connector' % self.board.name)
        if v.get('keypad') == 2 and self.board.lacks('serial_ports'):
            self.fail('keypad', 'the %s board has no serial port' % self.board.name)

        spindles = v.get('spindle')
        if spindles:
            with open(os.path.join(ROOT, 'grbl', 'spindle_control.h'), encoding='utf-8') as f:
                known = re.findall(r'#define SPINDLE_([A-Z0-9_]+)\s+\d+', f.read())
            names = re.split(r'[\s,]+', spindles.upper())
            for s in names:
                if s not in known:
                    self.fail('spindle', "there is no spindle called '%s'. They are: %s" % (s, ', '.join(known)))
            if len(names) > 4:
                self.fail('spindle', 'no more than four spindles')

        self.pico = self.found.get('processor-board', (self.board.pico,))[0]
        radio = net == 'wifi' or v.get('bluetooth') == 1
        if radio and 'processor-board' not in self.found:
            if self.pico not in ('pico', 'pico2'):
                self.fail('network' if net == 'wifi' else 'bluetooth', 'WiFi and pico bluetooth need a board with a Pico W; the %s board has none' % self.board.name)
            self.pico += '_w'

    def emit(self):
        v = self.values
        if self.board.symbol:
            self.defines.append((self.board.symbol, ''))
        self.defines += [(k, val) for k, val in self.board.symbols.items()]
        self.defines.append(('USB_SERIAL_CDC', 1))
        axes = v.get('axes', 3)

        for o in BY_NAME.values():
            value = v.get(o.name)
            if o.name == 'spindle':
                for i, s in enumerate(re.split(r'[\s,]+', value.upper()) if value else []):
                    self.defines.append(('SPINDLE%d_ENABLE' % i, 'SPINDLE_' + s))
            elif o.name == 'network':
                self.cmake['ADD_WIFI'] = value == 'wifi'
                self.cmake['ADD_ETHERNET'] = value == 'ethernet'
            elif o.name == 'ethernet-chip':
                chip = value or (5500 if self.board.caps.get('wiznet') == 5500 else 5105)
                if v.get('network') == 'ethernet':
                    self.defines.append((o.symbol, chip))
            elif o.name == 'bluetooth':
                # 1 is set by CMakeLists.txt together with the Bluetooth sources.
                self.cmake['ADD_BLUETOOTH'] = value == 1
                if value == 2:
                    self.defines.append((o.symbol, 2))
            elif o.name == 'axes':
                self.defines.append((o.symbol, axes))
            elif o.name == 'ganged':
                for a in sorted(set(value or '') | set(v.get('auto-square') or '')):
                    self.defines.append((o.symbol.replace('*', a), 1))
            elif o.kind == 'axes':
                self.defines += [(o.symbol.replace('*', a), 1) for a in value or '']
            elif o.kind == 'per-axis':
                self.defines += [(o.symbol.replace('*', AXES[i]), n + ('f' if '.' in n else '.0f')) for i, n in enumerate(value or [])]
            elif o.symbol.startswith('cmake:'):
                self.cmake[o.symbol[6:]] = bool(value)
            elif o.kind == 'flag' and o.default == 'yes':
                if o.needs:
                    # The network services: on unless told otherwise, FTP only with an SD card.
                    if o.name in v or (self.on(o.name) and (o.name != 'ftp' or self.on('sd-card') or self.on('web-ui'))):
                        self.defines.append((o.symbol, int(self.on(o.name))))
                elif value is False:
                    self.defines.append((o.symbol, 0))
            elif value:
                if o.kind == 'text':
                    value = '"%s"' % value.strip('"')
                self.defines.append((o.symbol, 1 if value is True else value))
        self.defines += self.raw

    def header(self):
        lines = ['// Written by scripts/machine.py from machines/%s.ini. Do not edit: change that file.' % self.name,
                 '#ifndef MACHINE_H', '#define MACHINE_H', '', '#define OVERRIDE_MY_MACHINE', '']
        lines += [('#define %s %s' % d).rstrip() for d in self.defines]
        return '\n'.join(lines + ['', '#endif', ''])

    def cmake_file(self):
        lines = ['# Written by scripts/machine.py from machines/%s.ini. Do not edit: change that file.' % self.name,
                 'set(PICO_BOARD %s)' % self.pico]
        lines += ['set(%s %s)' % (k, 'ON' if on else 'OFF') for k, on in self.cmake.items()]
        return '\n'.join(lines) + '\n'


# --- the commands ----------------------------------------------------------------------------------

def machine_path(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', name):
        raise Problem("'%s' will not do as a name: use letters, digits, - and _" % name)
    return os.path.join(MACHINES, name + '.ini')


def write_if_changed(path, text):
    # An unchanged machine.h keeps its date, or every build would compile everything.
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            if f.read() == text:
                return
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def generate(name, out):
    path = machine_path(name)
    if not os.path.exists(path):
        have = sorted(f[:-4] for f in os.listdir(MACHINES) if f.endswith('.ini'))
        raise Problem('there is no machines/%s.ini. There is: %s' % (name, ', '.join(have)))
    m = Machine(name, path)
    if m.problems:
        m.problems.sort(key=lambda p: int((re.match(r'line (\d+)', p) or [0, 0])[1]))
        raise Problem('machines/%s.ini:\n  %s' % (name, '\n  '.join(m.problems)))
    os.makedirs(out, exist_ok=True)
    cmake = os.path.join(out, 'machine.cmake')
    board = 'set(PICO_BOARD %s)\n' % m.pico
    if os.path.exists(cmake):
        with open(cmake, encoding='utf-8') as f:
            if board not in f.read():
                print('The processor board changed, so this build folder cannot be used again.')
                return NEEDS_CLEAN
    write_if_changed(os.path.join(out, 'machine.h'), m.header())
    write_if_changed(cmake, m.cmake_file())
    return 0


def new(name, board_name):
    path = machine_path(name)
    if os.path.exists(path):
        raise Problem('machines/%s.ini is already there' % name)
    board = find_board(board_name)
    lines = ['# Machine: %s' % name, '#',
             '# One option on a line. Take the # off an option to use it, and change the value to suit.',
             '# What is here is what the %s board supports. Without a line, an option is off,' % board.name,
             '# or as its description says.', '', 'board = %s' % board.name]
    if board.name == board.symbol:
        lines += ['processor-board = pico2   # pico, pico2 or pimoroni_pga2350']
    for title, group in OPTIONS:
        block = []
        for o in group:
            if o.cap and board.lacks(o.cap):
                continue
            if o.name == 'network' and board.lacks('wifi') and board.lacks('wiznet'):
                block = []
                break
            use = {'axes': '3', 'flash-files': 'upload', 'expressions': 'yes', 'rotation': 'yes'}.get(o.name)
            if o.name == 'ethernet-chip' and board.caps.get('wiznet') == 5500:
                continue
            block += ['', '# ' + o.help, ('%s = %s' % (o.name, use)) if use else '#%s = %s' % (o.name, o.example)]
        if block:
            lines += ['', '', '[%s]' % title] + block
    lines += ['', '', '[Anything else]', '',
              '# Any other grblHAL symbol can be set by its own name, in capitals. They are described in',
              '# grbl/config.h. DEFAULT_ ones are the starting values of the $ settings.',
              '#DEFAULT_HOMING_ENABLE = 1', '#DEFAULT_SOFT_LIMIT_ENABLE = 1', '']
    os.makedirs(MACHINES, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines))
    print('Wrote machines/%s.ini. Open it and choose the options.' % name)
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)
    g = sub.add_parser('generate'); g.add_argument('name'); g.add_argument('--out', required=True)
    n = sub.add_parser('new'); n.add_argument('name'); n.add_argument('--board', required=True)
    sub.add_parser('boards')
    a = p.parse_args()
    try:
        if a.command == 'generate':
            return generate(a.name, a.out)
        if a.command == 'new':
            return new(a.name, a.board)
        for b in load_boards():
            print(b.name)
        return 0
    except Problem as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
