#!/usr/bin/env python3
"""Plots non-production layers of a KiCad 5 board (default Cmts.User) to Gerber files.

Cmts.User is not in the production Gerber files, but it is part of the layer
images (render_layers.py) as in Pcbnew: Edge.Cuts and Cmts.User always on, then
one copper layer at a time. The board is only read, never saved.

Needs the KiCad 5 pcbnew module: run it through run_pcbnew.sh.

usage: ./run_pcbnew.sh tools/plot_user_layer.py BOARD.kicad_pcb OUTDIR [LAYER...]
       (LAYER as pcbnew names it, e.g. Cmts.User; the file is OUTDIR/<board>-Cmts_User.gbr)
"""
import os
import sys

import pcbnew


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    board_file, outdir = sys.argv[1], sys.argv[2]
    names = sys.argv[3:] or ["Cmts.User"]
    board = pcbnew.LoadBoard(board_file)
    os.makedirs(outdir, exist_ok=True)
    pctl = pcbnew.PLOT_CONTROLLER(board)
    popt = pctl.GetPlotOptions()
    popt.SetOutputDirectory(outdir)
    popt.SetFormat(pcbnew.PLOT_FORMAT_GERBER)
    popt.SetUseGerberAttributes(False)       # plain RS-274X: gerbv does not know the X2 attributes
    popt.SetPlotFrameRef(False)
    popt.SetPlotReference(True)
    popt.SetPlotValue(True)
    for name in names:
        layer = board.GetLayerID(name)
        if layer < 0:
            sys.exit("unknown layer %s" % name)
        pctl.SetLayer(layer)
        pctl.OpenPlotfile(name.replace(".", "_"), pcbnew.PLOT_FORMAT_GERBER, name)
        if not pctl.PlotLayer():
            sys.exit("could not plot %s" % name)
        print("Plotted %s -> %s" % (name, pctl.GetPlotFileName()))
        pctl.ClosePlot()


if __name__ == "__main__":
    main()
