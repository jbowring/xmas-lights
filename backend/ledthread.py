import math
import queue
import random
import struct
import threading
import time
import traceback
import typing

import numpy
import requests

import rpi_ws281x


class _ScriptException(Exception):
    def __init__(self, exception):
        super().__init__(self)
        self.exception = exception


class RGBStrip:
    """
    Drive RGB LEDs as if they were 3/4 as many RGBW LEDs

    rpi_ws281x always spends four colours' worth of time on each LED, so this avoids sending a blank fourth colour.
    """

    def __init__(self, led_count: int, pin: int):
        self.size = led_count
        rgbw_count = -(-led_count * 3 // 4)
        self.__buffer = bytearray(rgbw_count * 4)
        self.__strip = rpi_ws281x.PixelStrip(rgbw_count, pin, strip_type=rpi_ws281x.ws.SK6812_STRIP_BGRW)

    def begin(self):
        self.__strip.begin()

    def __setitem__(self, index: int, colour: int):
        self.__buffer[index * 3:index * 3 + 3] = colour.to_bytes(3, 'big')

    def set_all(self, result) -> bool:
        """Set LEDs from R, G, B rows, or return False if they need checking individually"""
        try:
            colours = numpy.asarray(result)
        except ValueError:
            return False

        if colours.dtype.kind not in 'biuf' or colours.ndim != 2 or colours.shape[1] != 3:
            return False
        if not ((colours >= 0) & (colours <= 255)).all():
            return False

        packed = colours.astype(numpy.uint8).tobytes()
        self.__buffer[:len(packed)] = packed
        return True

    def show(self):
        # Little-endian words match the byte order of SK6812_STRIP_BGRW
        for index, (word,) in enumerate(struct.iter_unpack('<I', self.__buffer)):
            self.__strip.setPixelColor(index, word)
        self.__strip.show()


class LEDThread(threading.Thread):
    def __init__(
            self,
            *,
            error_callback: typing.Callable[[typing.Any, str, int | None, str | None], typing.Any],
            led_strip: RGBStrip,
            external_globals: dict[str, typing.Callable] | None = None,
    ):
        super().__init__()
        self.__queue: queue.Queue = queue.Queue()
        self.__error_callback = error_callback
        self.__led_strip = led_strip
        self.calls = 0

        self.__led_strip.begin()

        # Global scope for script interpretation
        self.GLOBAL_SCOPE = {
            'math': math,
            'random': random,
            'numpy': numpy,
            'np': numpy,
            'requests': requests,
            '__builtins__': {
                'ArithmeticError': ArithmeticError,
                'AssertionError': AssertionError,
                'AttributeError': AttributeError,
                'BaseException': BaseException,
                'BaseExceptionGroup': BaseExceptionGroup,
                'BlockingIOError': BlockingIOError,
                'BrokenPipeError': BrokenPipeError,
                'BufferError': BufferError,
                'BytesWarning': BytesWarning,
                'ChildProcessError': ChildProcessError,
                'ConnectionAbortedError': ConnectionAbortedError,
                'ConnectionError': ConnectionError,
                'ConnectionRefusedError': ConnectionRefusedError,
                'ConnectionResetError': ConnectionResetError,
                'DeprecationWarning': DeprecationWarning,
                'EOFError': EOFError,
                'EncodingWarning': EncodingWarning,
                'EnvironmentError': EnvironmentError,
                'Exception': Exception,
                'ExceptionGroup': ExceptionGroup,
                'FileExistsError': FileExistsError,
                'FileNotFoundError': FileNotFoundError,
                'FloatingPointError': FloatingPointError,
                'FutureWarning': FutureWarning,
                'GeneratorExit': GeneratorExit,
                'IOError': IOError,
                'ImportError': ImportError,
                'ImportWarning': ImportWarning,
                'IndentationError': IndentationError,
                'IndexError': IndexError,
                'InterruptedError': InterruptedError,
                'IsADirectoryError': IsADirectoryError,
                'KeyError': KeyError,
                'KeyboardInterrupt': KeyboardInterrupt,
                'LookupError': LookupError,
                'MemoryError': MemoryError,
                'ModuleNotFoundError': ModuleNotFoundError,
                'NameError': NameError,
                'NotADirectoryError': NotADirectoryError,
                'NotImplemented': NotImplemented,
                'NotImplementedError': NotImplementedError,
                'OSError': OSError,
                'OverflowError': OverflowError,
                'PendingDeprecationWarning': PendingDeprecationWarning,
                'PermissionError': PermissionError,
                'ProcessLookupError': ProcessLookupError,
                'RecursionError': RecursionError,
                'ReferenceError': ReferenceError,
                'ResourceWarning': ResourceWarning,
                'RuntimeError': RuntimeError,
                'RuntimeWarning': RuntimeWarning,
                'StopAsyncIteration': StopAsyncIteration,
                'StopIteration': StopIteration,
                'SyntaxError': SyntaxError,
                'SyntaxWarning': SyntaxWarning,
                'SystemError': SystemError,
                'SystemExit': SystemExit,
                'TabError': TabError,
                'TimeoutError': TimeoutError,
                'TypeError': TypeError,
                'UnboundLocalError': UnboundLocalError,
                'UnicodeDecodeError': UnicodeDecodeError,
                'UnicodeEncodeError': UnicodeEncodeError,
                'UnicodeError': UnicodeError,
                'UnicodeTranslateError': UnicodeTranslateError,
                'UnicodeWarning': UnicodeWarning,
                'UserWarning': UserWarning,
                'ValueError': ValueError,
                'Warning': Warning,
                'ZeroDivisionError': ZeroDivisionError,
                '__build_class__': __build_class__,
                '__name__': '',
                'abs': abs,
                'all': all,
                'any': any,
                'bin': bin,
                'bool': bool,
                'bytearray': bytearray,
                'bytes': bytes,
                'callable': callable,
                'chr': chr,
                'classmethod': classmethod,
                'complex': complex,
                'delattr': delattr,
                'dict': dict,
                'dir': dir,
                'divmod': divmod,
                'enumerate': enumerate,
                'filter': filter,
                'float': float,
                'frozenset': frozenset,
                'getattr': getattr,
                'globals': globals,
                'hasattr': hasattr,
                'hash': hash,
                'help': help,
                'hex': hex,
                'id': id,
                'int': int,
                'isinstance': isinstance,
                'issubclass': issubclass,
                'iter': iter,
                'len': len,
                'list': list,
                'locals': locals,
                'map': map,
                'max': max,
                'memoryview': memoryview,
                'min': min,
                'next': next,
                'object': object,
                'oct': oct,
                'ord': ord,
                'pow': pow,
                'print': print,
                'property': property,
                'range': range,
                'repr': repr,
                'reversed': reversed,
                'round': round,
                'set': set,
                'setattr': setattr,
                'slice': slice,
                'sorted': sorted,
                'staticmethod': staticmethod,
                'str': str,
                'sum': sum,
                'super': super,
                'tuple': tuple,
                'type': type,
                'zip': zip,
            },
            'max_leds': self.__led_strip.size,
            't': 0.0,
        }

        if external_globals is not None:
            self.GLOBAL_SCOPE |= external_globals

    def set_pattern(self, pattern_id, pattern):
        if self.is_alive():
            self.__queue.put({
                'type': 'pattern',
                'payload': pattern | {'id': pattern_id},
            })

    def clear_pattern(self):
        if self.is_alive():
            self.__queue.put({
                'type': 'pattern',
                'payload': None,
            })

    def enable(self, enabled):
        if self.is_alive():
            self.__queue.put({
                'type': 'enable',
                'payload': bool(enabled),
            })

    def __turn_off(self):
        for led_index in range(self.__led_strip.size):
            self.__led_strip[led_index] = 0
        self.__led_strip.show()
        self.calls = 0

    def run(self) -> None:
        current_pattern = None
        enabled = False
        script = None
        start_time: float = 0
        global_scope: dict[str, typing.Any] = {}
        self.__turn_off()

        while True:
            # noinspection PyBroadException
            try:
                try:
                    message = self.__queue.get(not enabled or current_pattern is None)
                except queue.Empty:
                    global_scope['t'] = time.monotonic() - start_time
                else:
                    match message['type']:
                        case 'pattern':
                            current_pattern = message['payload']
                            try:
                                script = compile(current_pattern['script'], current_pattern['name'], 'exec')
                            except BaseException as exception:
                                raise _ScriptException(exception)

                            global_scope = self.GLOBAL_SCOPE.copy()
                            start_time = time.monotonic()
                        case 'enable':
                            enabled = message['payload']
                        case 'stop':
                            self.__turn_off()
                            break

                if not enabled or current_pattern is None:
                    self.__turn_off()
                elif script is not None:
                    try:
                        exec(script, global_scope)
                    except BaseException as exception:
                        raise _ScriptException(exception)

                    if 'result' not in global_scope:
                        raise ValueError("'result' not found in pattern script")

                    result: typing.Sequence[typing.Sequence[int | float]] = global_scope['result']
                    try:
                        size = len(result)
                    except TypeError:
                        raise TypeError("'result' must be an iterable (e.g. list or tuple)")

                    if size > self.__led_strip.size:
                        raise ValueError(f"'result' ({size}) is bigger than number of LEDs ({self.__led_strip.size})")

                    if not self.__led_strip.set_all(result):
                        for led_index, led in enumerate(result):
                            try:
                                led_len = len(led)
                            except TypeError:
                                raise TypeError("Each element of 'result' must be an iterable (e.g. list or tuple)")

                            if led_len != 3:
                                raise ValueError("Each element of 'result' must contain 3 values")

                            try:
                                led_int = tuple(int(colour) for colour in led)
                            except (TypeError, ValueError):
                                led_int = None

                            if led_int is None or any(colour < 0 or colour > 255 for colour in led):
                                raise ValueError('Each R, G, B value must be between 0 and 255')

                            self.__led_strip[led_index] = (
                                    ((led_int[0] & 0xff) << 16) |
                                    ((led_int[1] & 0xff) << 8) |
                                    ((led_int[2] & 0xff) << 0)
                            )
                    self.__led_strip.show()
            except BaseException as exception:
                self.__turn_off()
                if current_pattern is not None:
                    if isinstance(exception, _ScriptException):
                        traceback_exception = traceback.TracebackException.from_exception(exception.exception)
                    else:
                        traceback_exception = traceback.TracebackException.from_exception(exception)

                    exception_format = list(traceback_exception.format_exception_only())

                    if isinstance(exception, _ScriptException):
                        if hasattr(traceback_exception, 'lineno') and traceback_exception.lineno is not None:
                            line_number = int(traceback_exception.lineno)
                            exception_format = exception_format[1:]
                        elif traceback_exception.stack[-1].lineno is not None:
                            line_number = int(traceback_exception.stack[-1].lineno)

                        mark_message = ''.join(exception_format).rstrip()
                    else:
                        line_number = None
                        mark_message = None

                    self.__error_callback(
                        current_pattern['id'],
                        exception_format[-1].rstrip(),
                        line_number,
                        mark_message,
                    )
                    current_pattern = None

            self.calls += 1

    def stop(self):
        self.__queue.put({'type': 'stop'})
        if self.is_alive():
            self.join()
