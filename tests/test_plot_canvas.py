"""Drawing tests for the spectrum canvas (mspy/plot_canvas.py).

They need a display: CI runs the suite under xvfb-run. Without one (a
plain terminal session) they are skipped.

Both bugs covered here only appeared with wxPython 4.2 (wxWidgets 3.2,
GTK 3); wxPython 4.1 drew both correctly:

- the spectrum trace was never drawn, because DrawLines silently ignores
  a point list of floats;
- the mouse trackers were drawn with XOR and erased by drawing them
  again, which wxWidgets 3.2 on GTK 3 no longer does, so every cursor
  position label stayed on screen.
"""

import os
import sys

import numpy
import pytest

wx = pytest.importorskip('wx')

if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip('needs a display (run under xvfb-run)', allow_module_level=True)

import mspy
import mspy.plot

WIDTH, HEIGHT = 600, 400
BLUE = (0, 0, 255)


@pytest.fixture(scope='module')
def app():
    app = wx.App(False)
    yield app
    app.Destroy()


@pytest.fixture
def canvas(app):
    frame = wx.Frame(None, size=(WIDTH + 50, HEIGHT + 50))
    canvas = mspy.plot.canvas(frame, size=(WIDTH, HEIGHT))
    sizer = wx.BoxSizer(wx.VERTICAL)
    sizer.Add(canvas, 1, wx.EXPAND)
    frame.SetSizer(sizer)
    frame.Show()
    frame.Layout()
    wx.Yield()

    # a profile with three peaks on a low baseline
    mz = numpy.linspace(500., 1500., 2000)
    intensity = 2. + sum(a * numpy.exp(-((mz - c) / 2.) ** 2) for c, a in ((700, 100), (900, 60), (1200, 80)))
    scan = mspy.obj_scan.scan(profile=numpy.column_stack((mz, intensity)))
    container = mspy.plot.container([mspy.plot.spectrum(scan, spectrumColour=BLUE, showPoints=False, showInGel=False)])
    canvas.setProperties(showGel=False, showCurXPos=True, showCurYPos=True)
    canvas.setMFunction('cross')
    canvas.draw(container)

    yield canvas
    frame.Destroy()


def pixels(bitmap):
    """Bitmap as an (height, width, 3) uint8 array."""
    image = bitmap.ConvertToImage()
    return numpy.frombuffer(bytes(image.GetData()), dtype=numpy.uint8).reshape(image.GetHeight(), image.GetWidth(), 3)


def blue_pixels(array):
    return int(numpy.count_nonzero((array[:, :, 2] > 150) & (array[:, :, 0] < 100) & (array[:, :, 1] < 100)))


def composite(canvas):
    """What onPaint shows: the plot buffer with the mouse overlay on top."""
    bitmap = canvas.plotBuffer.GetSubBitmap(wx.Rect(0, 0, canvas.plotBuffer.GetWidth(), canvas.plotBuffer.GetHeight()))
    dc = wx.MemoryDC(bitmap)
    canvas.drawOverlay(dc)
    dc.SelectObject(wx.NullBitmap)
    return pixels(bitmap)


def move(canvas, x, y):
    evt = wx.MouseEvent(wx.wxEVT_MOTION)
    evt.SetPosition(wx.Point(int(x), int(y)))
    canvas.onMMotion(evt)


def test_draw_lines_with_float_points_draws(app):
    bitmap = wx.Bitmap(200, 100)
    dc = wx.MemoryDC(bitmap)
    dc.SetBackground(wx.WHITE_BRUSH)
    dc.Clear()
    dc.SetPen(wx.Pen(wx.BLACK, 3))
    dc.DrawLines(numpy.array([[10., 90.], [100., 10.], [190., 90.]]))
    dc.SelectObject(wx.NullBitmap)
    assert pixels(bitmap)[50, 55].tolist() == [0, 0, 0]


def test_spectrum_trace_is_drawn(canvas):
    assert blue_pixels(pixels(canvas.plotBuffer)) > 200


def test_cursor_tracker_leaves_no_trail(canvas):
    x1, y1, x2, y2 = canvas.plotCoords
    clean = pixels(canvas.plotBuffer).copy()

    # sweep the mouse across the plot
    for f in numpy.linspace(0.2, 0.8, 15):
        move(canvas, x1 + f * (x2 - x1), y1 + f * (y2 - y1))

    # mouse handlers must never draw into the plot buffer
    assert numpy.array_equal(pixels(canvas.plotBuffer), clean)

    # the overlay holds one crosshair, at the last position only
    assert canvas.mouseTracker
    shown = composite(canvas)
    last_x = int(x1 + 0.8 * (x2 - x1))
    last_y = int(y1 + 0.8 * (y2 - y1))
    assert shown[int(y1 + 0.5 * (y2 - y1)), last_x].tolist() == [0, 0, 0]

    # every changed pixel is on the last crosshair lines or in its label,
    # which is drawn next to it; nothing is left at earlier positions
    rows, cols = numpy.nonzero((shown != clean).any(axis=2))
    on_lines = (abs(cols - last_x) <= 1) | (abs(rows - last_y) <= 1)
    in_label = (abs(cols - last_x) <= 120) & (abs(rows - last_y) <= 60)
    assert len(rows) and (on_lines | in_label).all()

    # leaving the canvas removes the tracker
    canvas.onLeave(None)
    assert numpy.array_equal(composite(canvas), clean)


def test_zoom_box_is_shown_while_dragging_and_gone_after(canvas):
    x1, y1, x2, y2 = canvas.plotCoords
    clean = pixels(canvas.plotBuffer).copy()
    start = (int(x1 + 0.3 * (x2 - x1)), int(y1 + 0.3 * (y2 - y1)))
    end = (int(x1 + 0.6 * (x2 - x1)), int(y1 + 0.7 * (y2 - y1)))

    canvas.cursorPosition[2], canvas.cursorPosition[3] = start
    canvas.draggingStart = canvas.cursorPosition[:]
    canvas.mouseEvent = 'zoom'
    move(canvas, *end)

    shown = composite(canvas)
    assert not numpy.array_equal(shown, clean)
    assert numpy.array_equal(pixels(canvas.plotBuffer), clean)

    canvas.escMouseEvents()
    assert numpy.array_equal(composite(canvas), clean)
