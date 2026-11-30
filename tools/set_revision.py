#!/usr/bin/env python3
"""PCB revision of a KiCad 5 project, kept in one place.

KiCad 5 has no text variables (as BOARD_REV in KiCad 6+), so the revision is
the Rev of the title block of the root schematic, the same one that is already
printed in the schematic PDF, in the Gerber job file (ProjectId/Revision) and
in the interactive BOM. This tool keeps everything else equal to it:

  - the Rev of every sheet of the hierarchy (.sch)
  - the Rev of the PCB title block (.kicad_pcb)
  - the Rev of the sheet title blocks in the netlist (.net)
  - a "PCB V<rev>" text on the PCB, if the board has one (copper or silkscreen)

  set_revision.py --get          check that everything agrees, print the revision
  set_revision.py --check        the same, with a table of what was found
  set_revision.py X.Y [--date D] write the new revision (and the date, default today)

output_job.sh takes the revision from --get and stops if the files disagree, so
the zip, the BOM and the CPL can never be named for a revision the PCB does not
carry. The netlist is only a warning: Eeschema rewrites it when it is saved.

Revision format: <number>.<number> (1.2). Exit status 0 ok, 1 files that
disagree or a bad revision, 2 bad usage or KiCad open.

Only the standard library is used. Run it from the project directory, or give
--dir. It refuses to write while KiCad (Eeschema, Pcbnew) is open, because the
next save from the GUI would overwrite the change (--force to skip the check).
"""
import argparse
import datetime
import glob
import os
import re
import shutil
import subprocess
import sys

REV_RE = re.compile(r'^\d+\.\d+$')
SCH_REV = re.compile(r'^Rev "([^"\n]*)"[ \t]*(\r?)$', re.M)
SCH_DATE = re.compile(r'^Date "([^"\n]*)"[ \t]*(\r?)$', re.M)
SHEET_FILE = re.compile(r'^F1 "([^"\n]+\.sch)" \d+', re.M)
PCB_TB = re.compile(r'\(title_block\n(.*?)\n  \)', re.S)
PCB_REV = re.compile(r'(\(rev )("?)([^)"\n]*)("?\))')
PCB_DATE = re.compile(r'(\(date )("?)([^)"\n]*)("?\))')
PCB_TEXT = re.compile(r'(\(gr_text "PCB V)(\d+\.\d+)(")')
NET_REV = re.compile(r'^(\s+\(rev )([^)\n]*)(\))[ \t]*(\r?)$', re.M)
NET_DATE = re.compile(r'^(\s+\(date )(\d{4}-\d{2}-\d{2})(\))[ \t]*(\r?)$', re.M)


def read(path):
    with open(path, encoding='utf-8', errors='surrogateescape', newline='') as f:
        return f.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8', errors='surrogateescape', newline='') as f:
        f.write(text)


def die(msg, code=1):
    sys.stderr.write('set_revision: %s\n' % msg)
    sys.exit(code)


class Project:
    def __init__(self, directory):
        self.dir = os.path.abspath(directory)
        pros = sorted(glob.glob(os.path.join(self.dir, '*.pro')))
        if len(pros) != 1:
            die('expected one .pro in %s, found %d' % (self.dir, len(pros)), 2)
        self.name = os.path.basename(pros[0])[:-len('.pro')]
        self.root = os.path.join(self.dir, self.name + '.sch')
        self.pcb = os.path.join(self.dir, self.name + '.kicad_pcb')
        self.net = os.path.join(self.dir, self.name + '.net')
        for p in (self.root, self.pcb):
            if not os.path.isfile(p):
                die('%s not found' % p, 2)
        self.sheets = self.hierarchy()

    def hierarchy(self):
        """Root schematic and every sheet it includes, found from the F1 lines
        of its $Sheet blocks, so stray .sch files are left alone."""
        found, todo = [], [self.root]
        while todo:
            path = todo.pop(0)
            if path in found:
                continue
            if not os.path.isfile(path):
                die('sheet %s not found' % path, 2)
            found.append(path)
            for rel in SHEET_FILE.findall(read(path)):
                todo.append(os.path.join(self.dir, rel))
        return found

    def sheet_rev(self, path):
        m = SCH_REV.search(read(path))
        return m.group(1) if m else None

    def pcb_title(self):
        m = PCB_TB.search(read(self.pcb))
        if not m:
            die('no title_block in %s' % self.pcb, 2)
        return m.group(1)

    def pcb_rev(self):
        m = PCB_REV.search(self.pcb_title())
        return m.group(3) if m else None

    def pcb_texts(self):
        return PCB_TEXT.findall(read(self.pcb))

    def net_revs(self):
        if not os.path.isfile(self.net):
            return []
        return sorted({m.group(2) for m in NET_REV.finditer(read(self.net))})

    def found(self):
        """(where, revision) for every place that carries it, root first."""
        out = [(os.path.basename(p), self.sheet_rev(p)) for p in self.sheets]
        out.append((os.path.basename(self.pcb) + ' title block', self.pcb_rev()))
        for _, rev, _q in self.pcb_texts():
            out.append((os.path.basename(self.pcb) + ' text "PCB V%s"' % rev, rev))
        return out


def kicad_open():
    """Titles of KiCad windows (wmctrl) and processes that may have the files open."""
    seen = []
    if shutil.which('wmctrl'):
        r = subprocess.run(['wmctrl', '-l'], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if re.search(r'kicad|pcbnew|eeschema', line, re.I):
                seen.append(line.split(None, 3)[-1])
    r = subprocess.run(['pgrep', '-x', 'pcbnew|eeschema|kicad|cvpcb'], capture_output=True, text=True)
    if r.stdout.strip():
        seen.append('process(es) ' + ' '.join(r.stdout.split()))
    return seen


def check(prj, verbose):
    rows = prj.found()
    want = rows[0][1]
    bad = [(w, r) for w, r in rows if r != want]
    if verbose or bad:
        sys.stderr.write('revision found in the project:\n')
        for w, r in rows:
            sys.stderr.write('  %-50s %s%s\n' % (w, r, '' if r == want else '   <-- differs'))
    if want is None or not REV_RE.match(want):
        die('the root schematic has no revision like 1.2 (Rev "%s"): run '
            'tools/set_revision.py X.Y' % want)
    if bad:
        die('revision of the root schematic is %s, but %d place(s) differ: run '
            'tools/set_revision.py %s to align them' % (want, len(bad), want))
    nets = [r for r in prj.net_revs() if r != want]
    if nets:
        sys.stderr.write('warning: %s has revision %s in the sheet title blocks '
                         '(Eeschema rewrites it when the netlist is saved, or '
                         'run tools/set_revision.py %s)\n'
                         % (os.path.basename(prj.net), ','.join(nets), want))
    return want


def sub_once(pattern, repl, text, what):
    new, n = pattern.subn(repl, text)
    if n != 1:
        die('%s: expected 1 match, found %d' % (what, n))
    return new


def set_revision(prj, rev, date, dry):
    changes = []
    for path in prj.sheets:
        t = read(path)
        n = SCH_REV.sub(lambda m: 'Rev "%s"%s' % (rev, m.group(2)), t, count=1)
        n = SCH_DATE.sub(lambda m: 'Date "%s"%s' % (date, m.group(2)), n, count=1)
        if n == t and SCH_REV.search(t) is None:
            die('%s has no Rev line in its title block' % path)
        changes.append((path, t, n))
    t = read(prj.pcb)
    m = PCB_TB.search(t)
    tb = m.group(1)
    tb2 = sub_once(PCB_REV, lambda x: '%s%s%s%s' % (x.group(1), x.group(2), rev, x.group(4)), tb, 'PCB rev')
    tb2 = sub_once(PCB_DATE, lambda x: '%s%s%s%s' % (x.group(1), x.group(2), date, x.group(4)), tb2, 'PCB date')
    n = t[:m.start(1)] + tb2 + t[m.end(1):]
    n = PCB_TEXT.sub(lambda x: '%s%s%s' % (x.group(1), rev, x.group(3)), n)
    changes.append((prj.pcb, t, n))
    if os.path.isfile(prj.net):
        t = read(prj.net)
        n = NET_REV.sub(lambda x: '%s%s%s%s' % (x.group(1), rev, x.group(3), x.group(4)), t)
        n = NET_DATE.sub(lambda x: '%s%s%s%s' % (x.group(1), date, x.group(3), x.group(4)), n)
        changes.append((prj.net, t, n))
    for path, old, new in changes:
        state = 'changed' if old != new else 'unchanged'
        print('  %-9s %s' % (state, os.path.relpath(path, prj.dir)))
        if old != new and not dry:
            write(path, new)
    return len([c for c in changes if c[1] != c[2]])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('revision', nargs='?', help='new revision, e.g. 1.2')
    ap.add_argument('--get', action='store_true', help='check and print the revision')
    ap.add_argument('--check', action='store_true', help='check, with the table of what was found')
    ap.add_argument('--date', default=datetime.date.today().isoformat(),
                    help='title block date (default today, YYYY-MM-DD)')
    ap.add_argument('--dir', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    help='project directory (default: the one above tools/)')
    ap.add_argument('--dry-run', action='store_true', help='show what would change')
    ap.add_argument('--force', action='store_true', help='write even if KiCad seems open')
    a = ap.parse_args()
    prj = Project(a.dir)
    if a.get or a.check:
        print(check(prj, a.check))
        return 0
    if not a.revision:
        ap.print_usage(sys.stderr)
        return 2
    if not REV_RE.match(a.revision):
        die('revision "%s" is not like 1.2' % a.revision, 2)
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', a.date):
        die('date "%s" is not YYYY-MM-DD' % a.date, 2)
    if not a.dry_run and not a.force:
        seen = kicad_open()
        if seen:
            die('KiCad seems open (%s): close it first, its next save would overwrite '
                'the change (--force to write anyway)' % '; '.join(seen), 2)
    print('%s: revision %s, date %s%s' % (prj.name, a.revision, a.date, ' (dry run)' if a.dry_run else ''))
    n = set_revision(prj, a.revision, a.date, a.dry_run)
    if not a.dry_run:
        check(prj, False)
        print('%d file(s) written; revision %s everywhere' % (n, a.revision))
    return 0


if __name__ == '__main__':
    sys.exit(main())
