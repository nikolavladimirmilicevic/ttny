"""The manager game's data (cm.json): one league's clubs, squads and fixture list, and for every player a set of
attributes on a 40-99 scale in the manner of PES 2021 (the kinds of attributes and the positions, not its values).

Each attribute starts from the player's overall (the draft game's, where he has one; otherwise estimated from his
season), moved by his position's profile (a centre-forward finishes better than he tackles), then by what his season
says (goals, passes, dribbles, tackles, duels, saves, each per 90 minutes and compared with players in his position,
shrunk toward the middle when he has played little), by his height and weight (heading, jumping, physical contact,
balance) and by his age (pace fades after 28, stamina after 31), with a small fixed draw per player so no two are alike.
"""
import datetime, html, json, math, os, random, re, statistics
from statistics import NormalDist

# the union of PES 2021's attributes and CM 01/02's, duplicates merged (Speed/Pace, Jump/Jumping, Physical contact/
# Strength, Ball winning/Tackling, Offensive awareness/Off the ball, Defensive awareness/Positioning, Low pass/Passing,
# Place kicking/Set pieces, Ball control/Technique, GK catching/Handling, GK reflexes/Reflexes): the first 25 keep the
# PES keys the learned shapes use, the 13 after them are CM's that PES lacks (made from the rest, see derive_more)
ATTRS = [
    ('oa', 'Off the ball'), ('bc', 'Technique'), ('dr', 'Dribbling'), ('tp', 'Close control'),
    ('lp', 'Passing'), ('lf', 'Long passing'), ('fi', 'Finishing'), ('he', 'Heading'), ('pk', 'Set pieces'),
    ('cu', 'Curl'), ('sp', 'Pace'), ('ac', 'Acceleration'), ('kp', 'Shot power'), ('ju', 'Jumping'),
    ('pc', 'Strength'), ('ba', 'Balance'), ('st', 'Stamina'), ('da', 'Positioning'),
    ('bw', 'Tackling'), ('ag', 'Aggression'), ('ga', 'Command'), ('gc', 'Handling'),
    ('gl', 'Punching'), ('gr', 'Reflexes'), ('gh', 'Reach'),
    ('ls', 'Long shots'), ('cr', 'Crossing'), ('mk', 'Marking'), ('ay', 'Agility'),
    ('an', 'Anticipation'), ('bv', 'Bravery'), ('cv', 'Creativity'), ('de', 'Decisions'), ('dt', 'Determination'),
    ('fl', 'Flair'), ('ld', 'Leadership'), ('tw', 'Teamwork'), ('wr', 'Work rate')]
KEYS = [k for k, _ in ATTRS]
GKA = ['ga', 'gc', 'gl', 'gr', 'gh']
OUT = [k for k in KEYS[:20]]
MORE = KEYS[25:]

# each position's profile: how far each outfield attribute sits from the overall
_P = {
    #       oa  bc  dr  tp  lp  lf  fi  he  pk  cu  sp  ac  kp  ju  pc  ba  st  da   bw   ag
    'CF':  (6,  0,  -2, -2, -10, -14, 6,  0, -12, -8, -1, -1,  2, -2,  2, -4, -8, -35, -38, -15),
    'SS':  (4,  3,  2,  2,  -4, -8,  2, -10, -6, -2,  0,  2, -1, -12, -8, 0, -4, -33, -35, -18),
    'WF':  (2,  2,  5,  2,  -5, -7, -3, -16, -8,  0,  5,  6, -3, -14, -12, 2, -3, -32, -34, -20),
    'AMF': (2,  3,  1,  3,   3, -1, -4, -18, -4,  0, -4, -1, -3, -16, -12, 1, -3, -26, -28, -18),
    'WM':  (-2, 0,  2, -1,   0,  0, -8, -16, -6,  0,  3,  3, -4, -12, -10, 0,  4, -18, -18, -12),
    'CMF': (-4, 0, -3,  1,   4,  2, -10, -12, -6, -4, -6, -4, -2, -8, -4, -2,  6, -6, -4, -6),
    'DMF': (-14, -4, -8, -2,  2,  0, -20, -6, -12, -12, -8, -8, -4, -4,  2, -6,  4,  3,  4,  0),
    'CB':  (-26, -12, -18, -10, -6, -8, -30, 2, -20, -20, -8, -10, -6,  2,  4, -12, -4,  5,  4,  0),
    'FB':  (-14, -6, -6, -6,  -4, -2, -24, -8, -14, -8,  2,  1, -8, -6, -6, -4,  5,  0,  0, -4),
}
_GROUP = {'CF': 'CF', 'SS': 'SS', 'LWF': 'WF', 'RWF': 'WF', 'AMF': 'AMF', 'LMF': 'WM', 'RMF': 'WM', 'CMF': 'CMF',
          'DMF': 'DMF', 'CB': 'CB', 'LB': 'FB', 'RB': 'FB', 'GK': 'GK'}
# what a position's rating weighs (PES-like): the attributes that matter most there
_W = {
    'CF': {'oa': 3, 'fi': 3, 'bc': 2, 'he': 1.5, 'kp': 1, 'pc': 1, 'sp': 1, 'ac': 1, 'dr': 1},
    'SS': {'oa': 3, 'fi': 2, 'bc': 2, 'dr': 2, 'tp': 1, 'lp': 1, 'ac': 1, 'ba': 1},
    'WF': {'dr': 3, 'sp': 2, 'ac': 2, 'oa': 2, 'bc': 2, 'fi': 1, 'cu': 1, 'lp': 1},
    'AMF': {'lp': 3, 'bc': 2, 'tp': 2, 'oa': 2, 'dr': 2, 'lf': 1, 'fi': 1, 'cu': 1},
    'WM': {'lp': 2, 'lf': 2, 'dr': 2, 'sp': 2, 'st': 2, 'bc': 1, 'ac': 1, 'cu': 1},
    'CMF': {'lp': 3, 'lf': 2, 'bc': 2, 'tp': 1, 'st': 2, 'bw': 1, 'da': 1, 'oa': 1},
    'DMF': {'da': 3, 'bw': 3, 'lp': 2, 'pc': 1, 'st': 1, 'ag': 1, 'bc': 1, 'he': 1},
    'CB': {'da': 3, 'bw': 3, 'he': 2, 'pc': 2, 'ju': 1, 'sp': 1, 'ag': 1},
    'FB': {'da': 2, 'bw': 2, 'sp': 2, 'st': 2, 'lp': 1, 'lf': 1, 'ac': 1, 'dr': 1},
    'GK': {'ga': 3, 'gr': 3, 'gc': 2, 'gh': 2, 'gl': 1},
}
POSITIONS = ['GK', 'CB', 'LB', 'RB', 'DMF', 'CMF', 'LMF', 'RMF', 'AMF', 'LWF', 'RWF', 'SS', 'CF']
ST = ['apps', 'xi', 'min', 'rt', 'g', 'a', 'sh', 'sot', 'pas', 'kp', 'acc', 'tk', 'blk', 'int', 'du', 'duw', 'dra', 'drs',
      'drp', 'fd', 'fc', 'yc', 'rc', 'sv', 'gc', 'pks', 'pkm']
IX = {k: i for i, k in enumerate(ST)}


def ability(w):
    """A player's standing on a PES-like scale from the draft game's long-run percentiles (level and performance among
    every rated player in Europe, as normal scores), with a little of its overall (which carries his recent form), so an
    injury or a bad month does not make a star ordinary."""
    z = lambda q: NormalDist().inv_cdf(min(.995, max(.01, q if q is not None else .5)))
    a = 74 + 6 * (.6 * z(w.get('lvl')) + .4 * z(w.get('prf')))
    return .85 * a + .15 * (.9 * w['ovr'] + 3)


def clip(v, lo=40, hi=99):
    return max(lo, min(hi, v))


def pos_rating(a, pos):
    if PROF:
        f = PROF['rating'][pos]
        return sum(a[k] * w for k, w in zip(PROF['keys'], f['w'])) + f['c']
    w = _W[_GROUP[pos]]
    return sum(a[k] * x for k, x in w.items()) / sum(w.values())


# group-level patterns learned from a PES 2021 database (pipeline/cm_profiles.json: per position, the mean shape of each
# playing style over 30 or more players, how shape moves with height, weight, age and overall, the spread around it, and
# each position's rating formula). No individual player's values are in it or taken from it.
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cm_profiles.json'), encoding='utf-8') as _f:
        PROF = json.load(_f)
except Exception:
    PROF = None

# how a style shows in a season's numbers (z-scores per 90 against players in his position): a nudge to the weights
STYLE_STATS = {
    'Goal Poacher': {'g90': 1, 'drs90': -.5, 'kp90': -.5}, 'Fox in the Box': {'g90': .7, 'drs90': .5}, 'Target Man': {'duw': 1, 'drs90': -.5},
    'Dummy Runner': {'a90': .5, 'g90': .3}, 'Creative Playmaker': {'kp90': 1, 'a90': .5, 'drs90': .3}, 'Prolific Winger': {'g90': .7, 'drs90': .7},
    'Roaming Flank': {'drs90': .7, 'kp90': .5}, 'Cross Specialist': {'kp90': .7, 'a90': .5, 'drs90': -.3}, 'Classic No. 10': {'kp90': 1, 'acc': .5},
    'Hole Player': {'g90': .8, 'kp90': .3}, 'Box-to-Box': {'def90': .6, 'g90': .3}, 'Orchestrator': {'acc': 1, 'kp90': .5, 'def90': -.3},
    'Anchor Man': {'def90': .6, 'int90': .6, 'g90': -.5}, 'The Destroyer': {'def90': .8, 'fc90': .6, 'acc': -.3}, 'Build Up': {'acc': 1, 'def90': -.2},
    'Extra Frontman': {'g90': .8, 'kp90': .3}, 'Offensive Full-back': {'kp90': .7, 'a90': .5, 'drs90': .4}, 'Defensive Full-back': {'def90': .8, 'kp90': -.5},
    'Full-back Finisher': {'g90': 1}, 'Defensive Goalkeeper': {'sv90': .3},
}


def style_weights(prof, pos, f, z):
    """The playing styles a player may have, weighted: how common each is in his position, how close his height,
    weight, age and overall are to that style's average, and what his season's numbers say."""
    P = prof['pos'][pos]
    ws = {}
    tot_n = sum(g['n'] for g in P['styles'].values())
    for st, g in P['styles'].items():
        ll = 0.0
        for v, mu, sd in zip(f, g['f'], P['f_sd']):
            if v is not None and sd:
                ll -= ((v - mu) / sd) ** 2 / 2
        aff = sum(w * z(m) for m, w in STYLE_STATS.get(st, {}).items())
        ws[st] = (g['n'] / tot_n) * math.exp(.5 * ll + .8 * aff)
    t = sum(ws.values()) or 1
    return {k: v / t for k, v in ws.items()}


def _shape(prof, pos, o, ht, wt, age, z, rnd):
    """Attributes on his overall: the weighted mean shape of his likely styles, moved by the learned slopes for his
    height, weight, age and overall, plus a fixed draw as wide as the real spread around those means."""
    P = prof['pos'][pos]
    f = [ht, wt, age, o]
    ws = style_weights(prof, pos, f, z)
    K = prof['keys']
    shape = [0.0] * len(K)
    fmix = [0.0] * 4
    for st, w in ws.items():
        g = P['styles'][st]
        for i in range(len(K)): shape[i] += w * g['shape'][i]
        for j in range(4): fmix[j] += w * g['f'][j]
    for j in range(4):
        v = f[j] if f[j] is not None else fmix[j]
        d = v - fmix[j]
        for i in range(len(K)):
            shape[i] += P['slope'][j][i] * d
    a = {k: clip(o + shape[i] + rnd.gauss(0, .6 * P['resid_sd'][i])) for i, k in enumerate(K)}
    a['_style'] = max(ws, key=ws.get) if ws else None
    return a


def _stats(entry, season, tid):
    ss = (entry or {}).get('ss') or {}
    s = ss.get(f'{season}:{tid}')
    if not s:   # this season with another club, or last season: still him
        for k in sorted(ss, key=lambda k: -int(k.split(':')[0])):
            s = ss[k]; break
    return s


def _per90(s):
    m = s[IX['min']] if s else 0
    if not s or m < 1:
        return None
    f = 90.0 / m
    pas = s[IX['pas']]
    acc = s[IX['acc']]
    if acc > 100 and pas:      # some seasons give accurate passes as a count
        acc = 100.0 * acc / pas
    return {
        'min': m, 'rt': s[IX['rt']] or None,
        'g90': (s[IX['g']] - s[IX['pks']]) * f, 'a90': s[IX['a']] * f, 'sh90': s[IX['sh']] * f,
        'sot': s[IX['sot']] / s[IX['sh']] if s[IX['sh']] >= 5 else None,
        'kp90': s[IX['kp']] * f, 'acc': acc if pas >= 50 and 30 <= acc <= 100 else None,
        'def90': (s[IX['tk']] + s[IX['int']]) * f, 'int90': s[IX['int']] * f, 'past90': s[IX['drp']] * f,
        'drs90': s[IX['drs']] * f, 'drpct': s[IX['drs']] / s[IX['dra']] if s[IX['dra']] >= 8 else None,
        'duw': s[IX['duw']] / s[IX['du']] if s[IX['du']] >= 20 else None,
        'fc90': s[IX['fc']] * f, 'cards90': (s[IX['yc']] + 3 * s[IX['rc']]) * f,
        'sv90': s[IX['sv']] * f, 'gc90': s[IX['gc']] * f, 'share': s[IX['xi']] / max(1, s[IX['apps']]),
    }


def _rough_pos(sp, p90, ht, no):
    """A position for a player the draft game does not know, from the squad list's rough one and his season."""
    if sp == 'G':
        return 'GK'
    if sp == 'D':
        if ht and ht >= 183 or (p90 and p90['def90'] > 4.5 and p90['kp90'] < .6):
            return 'CB'
        return 'LB' if no in (3, 13, 23, 33) else 'RB' if no in (2, 12, 22, 32) else 'CB'
    if sp == 'M':
        if p90 and p90['def90'] > 3.8:
            return 'DMF'
        if p90 and (p90['drs90'] > 1.4 or p90['kp90'] > 1.8):
            return 'AMF'
        return 'CMF'
    if sp == 'F':
        if p90 and p90['drs90'] > 1.6 and (ht or 180) < 182:
            return 'LWF' if (no or 0) % 2 else 'RWF'
        return 'CF'
    return 'CMF'


def _shape_old(pos, g, o, ht, wt, age, z, rnd, p):
    """The first model (used only without cm_profiles.json): position profiles of my own."""
    a = {}
    if g == 'GK':
        for k in OUT: a[k] = clip(42 + rnd.uniform(0, 8) + (o - 70) * .15)
        for k, off in (('ga', 2), ('gc', 0), ('gl', -4), ('gr', 1), ('gh', 0)): a[k] = o + off + rnd.uniform(-3, 3)
    else:
        for i, k in enumerate(OUT): a[k] = o + _P[g][i] + rnd.uniform(-3, 3)
        for k in GKA: a[k] = clip(40 + rnd.uniform(0, 6))
    if ht:
        d = max(-12, min(12, ht - 182)); a['he'] += d * .6; a['ju'] += d * .5; a['ba'] -= d * .35
    fade = max(0, age - 28); a['sp'] -= fade * 1.6; a['ac'] -= fade * 1.8
    return a


def _style(a, pos):
    g = _GROUP[pos]
    if g == 'GK':
        return 'Offensive goalkeeper' if a['gl'] >= a['gc'] + 3 else 'Defensive goalkeeper'
    if g == 'CF':
        if a['he'] >= 80 and a['pc'] >= 80: return 'Target man'
        if a['oa'] >= a['bc'] + 4: return 'Goal poacher'
        if a['dr'] >= 80: return 'Fox in the box'
        return 'Deep-lying forward'
    if g == 'SS': return 'Creative playmaker' if a['lp'] >= a['fi'] else 'Dummy runner'
    if g == 'WF': return 'Prolific winger' if a['fi'] >= a['lp'] else 'Roaming flank'
    if g == 'AMF': return 'Hole player' if a['fi'] >= a['lp'] - 2 else 'Classic No. 10'
    if g == 'WM': return 'Cross specialist' if a['lf'] >= a['dr'] else 'Roaming flank'
    if g == 'CMF':
        if a['st'] >= 85 and a['bw'] >= 75: return 'Box-to-box'
        return 'Orchestrator' if a['lp'] >= 82 else 'Box-to-box'
    if g == 'DMF': return 'Anchor man' if a['bw'] >= a['lp'] else 'Orchestrator'
    if g == 'CB': return 'Build up' if a['lp'] >= 72 else 'Destroyer' if a['ag'] >= 75 else 'Extra frontman' if a['oa'] >= 62 else 'Build up'
    if g == 'FB': return 'Offensive full-back' if a['oa'] >= 68 else 'Defensive full-back'
    return ''


def display(e, pid):
    return re.sub(r'\s+', ' ', html.unescape(_display(e, pid))).strip()   # the API sends some names HTML-escaped ('Nico O&apos;Reilly') or with double spaces


def _display(e, pid):
    """The name he goes by, as in the draft game: 'L. Díaz' + first names 'Luis Fernando' -> 'Luis Díaz'; 'Evanilson'
    and 'Rayan' stay as they are; the full name from the API only when there is nothing else."""
    sq, firsts = e.get('sq') or '', (e.get('fn') or '').split()
    m = re.match(r'^([^\W\d_][a-z]?)\. ', sq)
    if m and firsts:
        first = next((f for f in firsts if f.startswith(m.group(1))), firsts[0])
        return first + ' ' + sq.split('. ', 1)[1]
    return sq or e.get('n') or str(pid)


AGE_REF = None   # the day ages are counted on: the 1st of July the game's season starts (build sets it), else today


def age_of(e, today):
    """Age on the day the game starts (1 July of the season) from his date of birth: the game adds a year each summer, so a man
    born in October is 25 at the start, not the 26 he is by December; the API's age when we do not have the date."""
    bd = e.get('bd')
    if bd:
        b, t = datetime.date.fromisoformat(bd[:10]), datetime.date.fromisoformat(AGE_REF or today)
        return t.year - b.year - ((t.month, t.day) < (b.month, b.day))
    a = e.get('age')
    return a if a and 14 <= a <= 45 else 25   # the API now and then gives a year in place of an age


def youth_ovr(age, base):
    """A young player with little senior football yet: rated by his age, a little above or below with the club."""
    return min(64, 50 + 2.5 * max(0, age - 16) + (base - 80) * .2)


VALUE_COEF = [2.7021, 0.135, -0.035, 0.1748, -0.127, -0.235, -0.0682, -0.062, -0.6654, 0.208, 0.2556, -0.13, -0.0518]


def inj_level(cm, pid, lastseen):
    """Injury proneness from the league's injury history (update.py: fixtures missed hurt over three seasons):
    1 rarely injured (0-3), 2 average (4-15), 3 injury prone (16+). None until that history is in, or for a player
    with no record who has not started in the league lately (new to it: not known)."""
    n = (cm or {}).get('injn')
    if not n:
        return None
    k = n.get(str(pid), 0)
    if not k and str(pid) not in {str(x) for x in (lastseen or {})}:
        return None
    return 1 if k <= 3 else 2 if k <= 15 else 3


def _shares(w, pos):
    m = dict(zip(w.get('pos') or [], w.get('pc') or []))
    v = [float(m.get(q, 0) or 0) for q in pos]
    t = sum(v)
    return [round(x / t, 2) for x in v] if t else None


def grid_pos(xi, grid):
    """A position from a lineup's grid ("row:column", row 1 the keeper, the last row the forwards, column 1 on the left)."""
    try:
        r, c = (int(x) for x in str(grid).split(':'))
        rows = [int(str(x[1]).split(':')[0]) for x in xi if x and x[1]]
        n = sum(1 for x in xi if x and str(x[1]).startswith(f'{r}:'))
    except (ValueError, IndexError):
        return None
    last = max(rows)
    if r == 1:
        return 'GK'
    wide = n >= 3 and c in (1, n)
    side = 'L' if c == 1 else 'R'
    if r == 2:
        return side + 'B' if n >= 4 and wide else 'CB'
    if r == last:
        return side + 'WF' if wide else 'CF'
    if r == last - 1 and last >= 5:
        return side + 'MF' if wide else 'AMF'
    return side + 'MF' if n >= 4 and wide else 'DMF' if r == 3 and last >= 5 else 'CMF'


LONG_OUT = 270   # days: a long-term injury's usual lay-off (a ruptured Achilles or cruciate), counted from his last start
LOOK_BACK = 400  # days: how far back a last start may be for a missing player to be looked into


def _listed(squads):
    out = set()
    for v in squads.values():
        if isinstance(v, dict):
            out.update(v.get('p') or [])
    return out


def absent_candidates(people, squads, lastseen, team_ids, season, today):
    """Players worth asking the API about: 5 or more appearances (or starts in our lineups) last season or this one with a club of
    this league, whose last start was for it within LOOK_BACK days, and who are in no club's squad list now."""
    listed, t0, out = _listed(squads), datetime.date.fromisoformat(today), []
    for pid, (d, tid, *_) in (lastseen or {}).items():
        if tid not in team_ids or pid in listed or not d:
            continue
        if (t0 - datetime.date.fromisoformat(d)).days > LOOK_BACK:
            continue
        ss = (people.get(str(pid)) or {}).get('ss') or {}
        apps = max(((ss.get(f'{y}:{tid}') or [0])[0] or 0) for y in (season - 1, season))
        starts = sum((lastseen[pid][2] or {}).values()) if len(lastseen[pid]) > 2 else 0
        if apps >= 5 or starts >= 5:
            out.append(pid)
    return out


def long_term_out(people, squads, lastseen, team_ids, season, today):
    """Players the squad lists leave out while they are long-term injured. Returns {player id: (club id, return date)}.
    With the API's word on them (transfers and injuries, see absent_candidates): still the club's (no move away since
    his last start for it) and an injury not yet over; back on its end date, or LONG_OUT days after it began.
    Without it: a regular last season, a start within LONG_OUT days but not in the season's final weeks, no match
    this season, and back LONG_OUT days after his last start."""
    listed, t0, out = _listed(squads), datetime.date.fromisoformat(today), {}
    cands = set(absent_candidates(people, squads, lastseen, team_ids, season, today))
    for pid in cands:
        d, tid = lastseen[pid][0], lastseen[pid][1]
        last = datetime.date.fromisoformat(d)
        e = people.get(str(pid)) or {}
        ss = e.get('ss') or {}
        if 'chk' in e:
            moved = [t for t in e.get('tr') or [] if t[0] >= d[:7] and t[1] != tid]
            if moved:   # transferred, loaned out or released since his last start
                continue
            hurt = [y for y in e.get('sl') or [] if y[1] and y[1] >= d and 'suspen' not in (y[0] or '').lower()
                    and (not y[2] or y[2] >= today)]
            if not hurt:
                continue
            y = hurt[-1]   # the injury that began after his last start
            start = datetime.date.fromisoformat(y[1][:10])
            back = datetime.date.fromisoformat(y[2][:10]) if y[2] else start + datetime.timedelta(days=LONG_OUT)
            if back <= t0:
                back = t0 + datetime.timedelta(days=21)   # past the usual lay-off, still not back: a few more weeks
            out[pid] = (tid, back.isoformat(), y[0])
            continue
        if (t0 - last).days > LONG_OUT or (t0 - last).days < 21 or d > f'{season}-05-10':
            continue
        if any(int(k.split(':')[0]) >= season for k in ss):
            continue
        if ((ss.get(f'{season - 1}:{tid}') or [0])[0] or 0) < 10:   # (our lineups' starts count other clubs too: not here)
            continue
        back = last + datetime.timedelta(days=LONG_OUT)
        if back > t0:
            out[pid] = (tid, back.isoformat(), None)
    return out


def _fold(s):
    import unicodedata
    return re.sub(r'[^a-z ]', '', unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower().replace('-', ' ')).strip()


TM_POS = {'goalkeeper': 'GK', 'centre-back': 'CB', 'left-back': 'LB', 'right-back': 'RB', 'defensive midfield': 'DMF',
          'central midfield': 'CMF', 'attacking midfield': 'AMF', 'left midfield': 'LMF', 'right midfield': 'RMF',
          'left winger': 'LWF', 'right winger': 'RWF', 'second striker': 'CF', 'centre-forward': 'CF'}


try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_facts.json'), encoding='utf-8') as _f:
        _tm = json.load(_f)
        TM_FACTS = _tm.get('players') or {}
        TM_SQUADS = {c: set(v) for c, v in (_tm.get('squads') or {}).items()}
except Exception:
    TM_FACTS, TM_SQUADS = {}, {}
# Transfermarkt's country names where the game (the API) spells them differently
TM_NAT = {"Cote d'Ivoire": "Côte d'Ivoire", 'DR Congo': 'Congo DR', 'Bosnia-Herzegovina': 'Bosnia and Herzegovina', 'Czech Republic': 'Czechia',
          'Korea, South': 'Korea Republic', 'Ireland': 'Republic of Ireland', 'The Gambia': 'Gambia', 'Curacao': 'Curaçao'}
TRAIT_PTS = 3
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cm_traits.json'), encoding='utf-8') as _f:
        TRAITS = json.load(_f).get('p') or {}
except Exception:
    TRAITS = {}


def load_handbook():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pl_handbook.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load_fixes():
    try:
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cm_fixes.json'), encoding='utf-8')).get('fixes') or []
    except (OSError, ValueError) as ex:
        print(f'  cm_fixes.json: {ex}')
        return []


def apply_fixes(rows, fixes, teams, wc, people, wp, season):
    """cm_fixes.json: put a player in a club (moving him from wherever the API has him), make him injured until a date,
    or take him out. A player the API does not know is made from what the entry gives (name, position, birth date)."""
    if not fixes:
        return
    def club_id(name):
        n = _fold(name)
        for t in teams:
            for cand in (t.get('name'), (wc.get(t['id']) or {}).get('name')):
                c = _fold(cand)
                if c and (c == n or n in c or c in n):
                    return t['id']
        return None
    def person(fx):
        if fx.get('id') and str(fx['id']) in people:
            return int(fx['id'])
        n = _fold(fx.get('player'))
        for pid, e in people.items():
            if n and n in (_fold(e.get('n')), _fold(e.get('sq')), _fold((e.get('fn') or '').split(' ')[0] + ' ' + (e.get('n') or '').split(' ')[-1])):
                return int(pid)
        return None
    for fx in fixes:
        pid = person(fx)
        if fx.get('remove'):
            rows[:] = [r for r in rows if r['pid'] != pid]
            continue
        tid = club_id(fx.get('club'))
        if not tid:
            print(f"  cm_fixes: no club {fx.get('club')!r} for {fx.get('player')!r}")
            continue
        pos = fx.get('pos'); pos = TM_POS.get(str(pos).lower(), pos) if pos else None
        hit = next((r for r in rows if pid is not None and r['pid'] == pid), None)
        if hit:
            hit['tid'] = tid
        else:
            if pid is None:   # not in the API at all: a made-up id that stays the same from run to run
                pid = -(int.from_bytes(_fold(fx.get('player')).encode()[:6].ljust(6, b'.'), 'big') % 10 ** 9)
                e = {'n': fx.get('player'), 'sq': fx.get('player'), 'nat': fx.get('nat'), 'bd': fx.get('dob'), 'no': fx.get('no'), **({'age': fx['age']} if fx.get('age') else {})}
            else:
                e = dict(people.get(str(pid)) or {})
            s = _stats(e, season, tid)
            hit = {'pid': pid, 'tid': tid, 'e': e, 'w': wp.get(pid), 'p90': _per90(s), 'st': s}
            rows.append(hit)
        if pos:
            hit['gp'] = pos; hit['fixpos'] = pos
            if hit['w'] and hit['w'].get('prim') != pos:
                old = dict(zip(hit['w'].get('pos') or [], hit['w'].get('pc') or []))
                npos = [pos] + [q for q in (hit['w'].get('pos') or []) if q != pos]
                hit['w'] = dict(hit['w'], prim=pos, pos=npos, pc=[old.get(q, 0) for q in npos])
        if fx.get('no') is not None:
            hit['e'] = dict(hit['e'], no=fx['no'])
        if fx.get('name'):   # the name he goes by, where the API's differs
            hit['e'] = dict(hit['e'], sq=fx['name'], n=fx['name'], fn='')
        if fx.get('ovr'):
            hit['fix_ovr'] = float(fx['ovr'])
        if fx.get('out'):
            hit['back'] = fx['out']; hit['why'] = fx.get('why')
        if fx.get('lo'):   # out on loan at another club until the summer (Transfermarkt)
            hit['lo'] = fx['lo']
        if fx.get('dob'):   # Transfermarkt's date of birth over the API's
            hit['e'] = {k: v for k, v in dict(hit['e'], bd=fx['dob']).items() if k != 'age'}


def api_positions(prim, w, gc):
    """A player's positions with Transfermarkt's as the main one: the others from the draft game (w), else from his
    starts in the line-ups held (gc, twice or more); the shares of his starts, same order (None if unknown)."""
    if w and w.get('pos'):
        pl, pcl = list(w['pos']), list(w.get('pc') or [])
    else:
        gc = gc or {}
        order = sorted(gc, key=lambda k: -gc[k])
        pl = order[:1] + [k for k in order[1:] if gc[k] >= 2]; pcl = [gc[k] for k in pl]
    old = dict(zip(pl, pcl)) if len(pcl) == len(pl) else {}
    pl = [prim] + [q for q in pl if q != prim and (q == 'GK') == (prim == 'GK')]
    sh = _shares({'pos': pl, 'pc': [old.get(q, 0) for q in pl]}, pl) if len(pl) > 1 and old else None
    return pl, sh


# how much each position's rating owes to the CM attributes (a fifth of it; the rest is the PES formula)
NEWW = {'CF': {'ls': 1, 'an': 2, 'de': 1, 'fl': 1, 'bv': 1, 'ay': 1}, 'SS': {'ls': 1, 'cv': 2, 'an': 1, 'fl': 2, 'de': 1, 'ay': 1},
        'WF': {'cr': 2, 'fl': 2, 'ay': 2, 'an': 1, 'de': 1}, 'AMF': {'cv': 3, 'de': 2, 'fl': 1, 'ls': 1, 'an': 1},
        'WM': {'cr': 3, 'wr': 2, 'tw': 1, 'de': 1, 'cv': 1}, 'CMF': {'de': 2, 'tw': 2, 'wr': 2, 'cv': 1, 'an': 1},
        'DMF': {'mk': 1, 'an': 2, 'de': 2, 'tw': 2, 'wr': 1, 'bv': 1}, 'CB': {'mk': 3, 'an': 2, 'bv': 2, 'de': 1, 'ld': 1},
        'FB': {'cr': 2, 'mk': 2, 'wr': 2, 'an': 1, 'tw': 1}, 'GK': {'an': 2, 'de': 2, 'ld': 1, 'bv': 1}}


def ext_rating(a, pos):
    w = NEWW[_GROUP[pos]]
    return .8 * pos_rating(a, pos) + .2 * sum(a.get(k, 60) * x for k, x in w.items()) / sum(w.values())


def derive_more(a, pos, o, age, ht, z, rnd):
    """The CM attributes PES has no counterpart for, from the PES ones beside them, his position, age and height and his
    season's numbers (z), with a fixed draw per player: technique-like ones (long shots, crossing, marking, agility) from
    their nearest PES attributes; the mental ones from how he reads the game (positioning, off the ball, passing) and from
    experience (age), the rest round his overall."""
    g = _GROUP[pos]; gk = g == 'GK'; age = age or 26; ht = ht or 180
    wide = g in ('WF', 'WM', 'FB'); att = g in ('CF', 'SS', 'WF', 'AMF'); mid = g in ('AMF', 'WM', 'CMF', 'DMF'); back = g in ('CB', 'FB', 'DMF')
    exp = max(-6, min(6, (age - 24) * .7)) if age <= 33 else 6 - (age - 33) * .5
    n = lambda sd=3: rnd.gauss(0, sd)
    r = {}
    r['ls'] = .45 * a['kp'] + .35 * a['fi'] + .2 * a['cu'] + 1.5 * z('sh90') + n()
    r['cr'] = .5 * a['lf'] + .3 * a['cu'] + .2 * a['dr'] + (4 if wide else -4) + 1.5 * z('kp90') + n()
    r['mk'] = .6 * a['da'] + .25 * a['bw'] + .15 * a['pc'] + 1 * z('int90') + n()
    r['ay'] = .4 * a['ba'] + .3 * a['ac'] + .3 * a['dr'] - (ht - 180) * .3 + n()
    ref = o
    r['an'] = (.6 * a['ga'] + .4 * o if gk else (.7 * a['da'] + .3 * o if back else .75 * a['oa'] + .25 * o if att else .35 * a['da'] + .35 * a['oa'] + .3 * o)) + exp + n()
    r['bv'] = (.5 * a['gc'] + .5 * o if gk else .4 * a['ag'] + .3 * a['pc'] + .3 * a['he']) + 1.5 * z('duw') + n(4)
    r['cv'] = (.4 * a['lp'] + .3 * a['lf'] + .3 * a['bc']) + (3 if att or mid else -6) + 2 * z('kp90') + n()
    r['de'] = (.5 * ref + .5 * (.6 * a['ga'] + .4 * o) if gk else .35 * a['lp'] + .35 * (a['da'] if back else a['oa']) + .3 * o) + exp + n()
    r['dt'] = ref - 2 + exp * .4 + n(5)
    r['fl'] = (.4 * a['dr'] + .3 * a['cu'] + .3 * a['tp']) + (4 if att else -3) - max(0, age - 27) * .5 + 1 * z('drs90') + n(4)
    r['ld'] = ref - 8 + (age - 24) * 1.1 + (3 if g in ('CB', 'GK', 'DMF') else 0) + n(5)
    r['tw'] = ref - 3 + (3 if mid or g == 'FB' else 0) + .3 * (a['st'] - o) + n(4)
    r['wr'] = .5 * a['st'] + .3 * a['ag'] + .2 * o + (3 if mid or g == 'FB' else -2 if g in ('CF', 'GK') else 0) + 1 * z('def90') + n()
    for k, v in r.items():
        a[k] = v
    return a


def make_attrs(pid, pos, pos_list, o, ht, wt, age, z, rnd, p=None):
    """A player's attributes and his rating in every position: the learned shape of his position at his overall (height,
    weight, age), moved by his season's numbers where there are any (z), his PES character traits by his API id, and each
    other position rated against his own (a position he plays: as is; same group: -3; else -6). Shared by every league."""
    g = _GROUP[pos]
    a = _shape(PROF, pos, o, ht, wt, age, z, rnd) if PROF else _shape_old(pos, g, o, ht, wt, age, z, rnd, p)
    style_pick = a.pop('_style', None)
    # his season moves attributes against each other (the shift below keeps his position's rating on his overall)
    if g == 'GK':
        a['gr'] += 2 * z('sv90'); a['ga'] -= 1.5 * z('gc90'); a['gc'] += 1 * z('sv90')
    else:
        a['fi'] += 2 * z('g90') + 1 * z('sot'); a['oa'] += 1.5 * z('g90') + 1 * z('a90')
        a['lp'] += 2 * z('acc') + 1 * z('kp90'); a['lf'] += 1.5 * z('kp90'); a['tp'] += 1 * z('acc')
        a['dr'] += 2 * z('drs90') + 1 * z('drpct'); a['ba'] += 1 * z('drpct')
        a['bw'] += 2 * z('def90'); a['da'] += 1.5 * z('int90') - 1.5 * z('past90')
        a['pc'] += 2 * z('duw'); a['ag'] += 1.5 * z('fc90') + 1 * z('cards90')
        a['cu'] += 1 * z('a90')
    own = GKA if g == 'GK' else OUT
    # his character (pipeline/cm_traits.json: the few attributes that stand out in his PES 2021 profile, names only):
    # +3 on his strengths, -3 on his weaknesses, the rest shifted so his position's rating stays where it was
    tr = TRAITS.get(str(pid))
    if tr and PROF:
        before = pos_rating({k: clip(v) for k, v in a.items()}, pos)
        for k in tr.get('s', []): a[k] += TRAIT_PTS
        for k in tr.get('w', []): a[k] -= TRAIT_PTS
        rest = [k for k in own if k not in tr.get('s', []) and k not in tr.get('w', [])]
        wk = dict(zip(PROF['keys'], PROF['rating'][pos]['w']))
        wsum = sum(wk.get(k, 0) for k in rest)
        if wsum > .05:
            shift = (before - pos_rating({k: clip(v) for k, v in a.items()}, pos)) / wsum
            for k in rest: a[k] += shift
    if not PROF:   # the old profiles: shift so his position's rating lands on his overall
        shift = o - pos_rating(a, pos)
        for k in own:
            a[k] = clip(a[k] + shift)
    # (with the learned shapes, attributes already sit around his overall as they do at that level; the rating
    # formula, linear, runs a little low for the very best, so other positions are rated against his own)
    derive_more(a, pos, o, age, ht, z, random.Random(f'more-{pid}'))
    base = ext_rating({k: clip(v) for k, v in a.items()}, pos)
    a = {k: int(round(clip(a[k]))) for k in KEYS}
    ratings = {q: int(round(clip(o + ext_rating(a, q) - base + (0 if q in pos_list else -3 if _GROUP[q] == g else -6)))) for q in POSITIONS}
    ratings[pos] = int(round(o))
    style = (style_pick if style_pick and style_pick != '---' else None) or _style(a, pos)
    return a, ratings, style


def build(world, people, squads, cm, cm_fx, kits, alias, season, today, lastseen=None, fixes=None):
    """cm.json as a dict, or None while the league's clubs are not all in."""
    global AGE_REF; AGE_REF = f'{int(season)}-07-01' if season else None
    teams = cm.get('teams') or []
    if not teams:
        return None
    wp = {p['id']: p for p in world.get('players', [])}
    wc = {c['id']: c for c in world.get('clubs', [])}
    rows = []
    for t in teams:
        sq = squads.get(str(t['id']))
        if not sq:
            continue
        for pid in sq['p']:
            e = people.get(str(pid)) or {}
            w = wp.get(pid)
            s = _stats(e, season, t['id'])
            ls = (lastseen or {}).get(pid) or (lastseen or {}).get(str(pid))
            gc = (ls[2] if ls and len(ls) > 2 else None) or {}
            rows.append({'pid': pid, 'tid': t['id'], 'e': e, 'w': w, 'p90': _per90(s), 'st': s, 'gc': gc,
                         **({'gp': max(gc.items(), key=lambda kv: kv[1])[0]} if gc else {})})
    longs = long_term_out(people, squads, lastseen, {t['id'] for t in teams if squads.get(str(t['id']))}, season, today)
    for pid, (tid, back, why) in longs.items():
        e = people.get(str(pid)) or {}
        s = _stats(e, season, tid)
        rows.append({'pid': pid, 'tid': tid, 'e': e, 'w': wp.get(pid), 'p90': _per90(s), 'st': s, 'back': back, 'why': why, 'gp': max((lastseen[pid][2] or {'CMF': 0}).items(), key=lambda kv: kv[1])[0], 'gc': lastseen[pid][2] or {}})
    apply_fixes(rows, fixes, teams, wc, people, wp, season)
    if not rows:
        return None
    # an overall for those the draft game does not rate: from the season's rating, starts and club, fitted on those it does
    fit = [(ability(r['w']), r['p90']['rt'], r['p90']['share'], math.log1p(r['p90']['min'])) for r in rows
           if r['w'] and r['w'].get('ovr') and r['p90'] and r['p90']['rt'] and r['p90']['min'] >= 300]
    coef = None
    if len(fit) >= 40:
        # least squares on [1, rating, share, log minutes]
        X = [[1, f[1], f[2], f[3]] for f in fit]; y = [f[0] for f in fit]
        n = 4
        A = [[sum(X[k][i] * X[k][j] for k in range(len(X))) for j in range(n)] for i in range(n)]
        b = [sum(X[k][i] * y[k] for k in range(len(X))) for i in range(n)]
        for i in range(n):   # Gauss-Jordan
            piv = A[i][i] or 1e-9
            for j in range(n): A[i][j] /= piv
            b[i] /= piv
            for r2 in range(n):
                if r2 != i:
                    fct = A[r2][i]
                    for j in range(n): A[r2][j] -= fct * A[i][j]
                    b[r2] -= fct * b[i]
        coef = b
    club_ovr = {}
    for t in teams:
        known = sorted((ability(r['w']) for r in rows if r['tid'] == t['id'] and r['w'] and r['w'].get('ovr')), reverse=True)[:14]
        club_ovr[t['id']] = statistics.mean(known) if len(known) >= 8 else None
    league_mid = statistics.median([v for v in club_ovr.values() if v] or [72])
    for r in rows:
        if r['w'] and r['w'].get('ovr'):
            r['ovr'] = ability(r['w']); continue
        base = (club_ovr.get(r['tid']) or league_mid - 4)
        p = r['p90']
        if coef and p and p['rt'] and p['min'] >= 200:
            est = coef[0] + coef[1] * p['rt'] + coef[2] * p['share'] + coef[3] * math.log1p(p['min'])
            k = min(1, p['min'] / 1200)
            age = age_of(r['e'], today)
            # what to expect of him before his minutes speak: a young player is rated by his age, not by his club
            prior = youth_ovr(age, base) if age <= 21 else base - 6
            r['ovr'] = k * est + (1 - k) * prior
        elif age_of(r['e'], today) <= 21 and (not p or p['min'] < 200):
            r['ovr'] = youth_ovr(age_of(r['e'], today), base)   # an academy player with (almost) no senior football
        else:
            r['ovr'] = base - 8 - (0 if p else 4)
    for r in rows:   # an overall set by hand in cm_fixes.json wins
        if r.get('fix_ovr'):
            r['ovr'] = r['fix_ovr']
    # a teenager rated on a handful of starts: weighed toward what his age promises until he has ten
    for r in rows:
        age = age_of(r['e'], today)
        if age <= 20:
            ls = (lastseen or {}).get(r['pid'])
            n = sum((ls[2] or {}).values()) if ls and len(ls) > 2 else 0
            if n < 10:
                k = n / 10
                r['ovr'] = k * r['ovr'] + (1 - k) * min(r['ovr'], max(youth_ovr(age, club_ovr.get(r['tid']) or league_mid - 4), r['ovr'] - 10))
    # positions
    for r in rows:
        w, e = r['w'], r['e']
        if w and w.get('prim'):
            r['pos'] = list(w.get('pos') or [w['prim']]); r['prim'] = w['prim']
        else:
            r['prim'] = r.get('gp') or _rough_pos(e.get('sp'), r['p90'], e.get('ht'), e.get('no')); r['pos'] = [r['prim']]
            # a club outside the ranked list (no Draft data): his positions from this league's line-ups, as the Draft
            # reads them: every position he started in at least twice, most starts first
            gc = r.get('gc') or {}
            if gc:
                order = sorted(gc, key=lambda k: -gc[k])
                r['pos'] = [order[0]] + [k for k in order[1:] if gc[k] >= 2]
                r['prim'] = order[0]
                r['gw'] = {'pos': r['pos'], 'pc': [gc[k] for k in r['pos']]}
            fp = r.get('fixpos')   # a position set in cm_fixes.json (Transfermarkt's) is his main one
            if fp and r['prim'] != fp:
                gw = r.get('gw') or {'pos': list(r['pos']), 'pc': [gc.get(k, 0) for k in r['pos']]}
                old = dict(zip(gw['pos'], gw['pc']))
                r['pos'] = [fp] + [k for k in r['pos'] if k != fp]; r['prim'] = fp
                r['gw'] = {'pos': r['pos'], 'pc': [old.get(k, 0) for k in r['pos']]}
    # z-scores of season numbers within each position group, shrunk toward 0 by minutes
    metrics = ['g90', 'a90', 'sot', 'kp90', 'acc', 'def90', 'int90', 'past90', 'drs90', 'drpct', 'duw', 'fc90', 'cards90', 'sv90', 'gc90']
    groups = {}
    for r in rows:
        if r['p90'] and r['p90']['min'] >= 270:
            groups.setdefault(_GROUP[r['prim']], []).append(r)
    norm = {}
    for g, L in groups.items():
        for m in metrics:
            vals = [x['p90'][m] for x in L if x['p90'].get(m) is not None]
            if len(vals) >= 6:
                mu = statistics.mean(vals); sd = statistics.pstdev(vals) or 1
                norm[(g, m)] = (mu, sd)
    _CTX['norm'] = norm; _CTX['coef'] = coef
    out_players = []
    for r in rows:
        e, p, pos = r['e'], r['p90'], r['prim']
        g = _GROUP[pos]
        rnd = random.Random(f"cm-{r['pid']}")
        o = r['ovr']   # already on the PES-like scale
        def z(m):
            if not p or p.get(m) is None or (g, m) not in norm:
                return 0.0
            mu, sd = norm[(g, m)]
            return max(-2.5, min(2.5, (p[m] - mu) / sd)) * min(1, p['min'] / 1500)
        ht, wt, age = e.get('ht'), e.get('wt'), age_of(e, today)
        a, ratings, style = make_attrs(r['pid'], pos, r['pos'], o, ht, wt, age, z, rnd, p)
        rating = ratings[pos]
        val = round(max(.2, (math.exp((rating - 60) / 7.5) * .9) * (1.25 if age <= 23 else 1 if age <= 28 else max(.25, 1 - (age - 28) * .12))), 1)
        w = r['w'] or {}
        st = r['st']
        out_players.append({'id': r['pid'], 'n': display(e, r['pid']) if (e.get('sq') or e.get('n')) else (w.get('name') or str(r['pid'])), 'nat': e.get('nat') or w.get('nat'),
                            'age': age, **({'bd': e['bd'][:10]} if e.get('bd') else {}), 'no': e.get('no'), 'club': r['tid'], 'prim': pos, 'pos': r['pos'], 'ht': ht, 'wt': wt,
                            'ovr': rating, 'r': ratings, 'a': a, 'style': style, 'val': val,
                            **({'nt': 1} if w.get('nt') else {}),   # plays for his country (call-ups); not shown **({'inj': inj_level(cm, r['pid'], lastseen)} if inj_level(cm, r['pid'], lastseen) else {}),
                            # how his starts split over his registered positions (shares, same order as 'pos')
                            **({'pc': _shares(w if w.get('pc') else (r.get('gw') or {}), r['pos'])} if len(r['pos']) > 1 else {}),
                            # no numbers from the season under way: the game always starts from zero (Nikola's rule)
                            **({'out': r['back']} if r.get('back') else {}), **({'outw': r['why']} if r.get('why') else {}), **({'lo': r['lo']} if r.get('lo') else {})})
    # market values: a log-linear fit of the Transfermarkt squad values Nikola supplied for the 20 clubs (Nov 2026,
    # 484 players, € at 0.855 to the £) on our own numbers only: rating, age, club strength, position, national-team
    # starts, goals + assists per start. Only these coefficients are kept, no single player's value; +13% for the
    # fit's pull to the middle (the league's total matches Transfermarkt's)
    _wof = {r['pid']: (r['w'] or {}) for r in rows}
    _cq = {}
    for x in out_players: _cq.setdefault(x['club'], []).append(x['ovr'])
    _cq = {c: statistics.mean(sorted(v, reverse=True)[:14]) for c, v in _cq.items()}
    for x in out_players:
        o, ag, w = x['ovr'], x['age'] or 26, _wof.get(x['id'], {})
        gkx = x['prim'] == 'GK'
        if gkx: ag -= 3   # keepers peak and decline about three years later than outfield players
        nt = min(w.get('nt', 0) or 0, 20); ga = ((w.get('ga', 0) or 0) + (w.get('aa', 0) or 0)) / max(1, w.get('starts', 1) or 1)
        f = [1, o - 75, max(0, o - 80), max(0, o - 86), ag - 26, max(0, ag - 29), max(0, 23 - ag), _cq[x['club']] - 75,
             x['prim'] == 'GK', x['prim'] in ('CF', 'SS', 'LWF', 'RWF', 'AMF'), math.log1p(nt), min(ga, 1.2), bool(w)]
        v = 1.13 * math.exp(sum(c * float(z) for c, z in zip(VALUE_COEF, f))) * (1.2 if gkx else 1)   # with the age shift, keepers land on Transfermarkt's level
        x['val'] = round(v, 1) if v >= 1 else round(max(.05, v), 2)
        t = TM_FACTS.get(str(x['id'])) or {}
        if t.get('eur') is not None:   # Transfermarkt's own value wins (€ to £ at the game's rate)
            x['val'] = round(t['eur'] / 1.17, 1) if t['eur'] >= 1.17 else round(max(.05, t['eur'] / 1.17), 2)
        if t.get('con'):
            x['cy'] = t['con']
        if t.get('dob'):   # Transfermarkt's birth date, height and foot over the API's
            x['bd'] = t['dob']; x['age'] = age_of({'bd': t['dob']}, today)
        if t.get('ht'):
            x['ht'] = t['ht']
        if t.get('ft'):
            x['ft'] = t['ft']
        _join(x, t)
    # shirt numbers: the API's lists can be out of date, two players with one number; it stays with the one who has
    # played more for the club these two seasons, the other goes without
    by = {}
    for x in out_players:
        if x['no'] is not None:
            by.setdefault((x['club'], x['no']), []).append(x)
    for L in by.values():
        if len(L) > 1:
            apps = lambda x: sum(((people.get(str(x['id'])) or {}).get('ss') or {}).get(f'{y}:{x["club"]}', [0])[0] or 0 for y in (season - 1, season))
            L.sort(key=apps, reverse=True)
            for x in L[1:]:
                x['no'] = None
    clubs = []
    for t in teams:
        mine = sorted((p['ovr'] for p in out_players if p['club'] == t['id']), reverse=True)[:16]
        if not mine:
            continue
        c = wc.get(t['id']) or {}
        nm = c.get('name') or t['name']
        kit = kits.get(nm) or kits.get(alias.get(nm, '')) or kits.get(t['name']) or kits.get(alias.get(t['name'], ''))
        clubs.append({'id': t['id'], 'name': nm, 'code': t.get('code'), 'city': t.get('city'), 'venue': t.get('venue'), 'cap': t.get('cap'),
                      'kit': kit, 'elo': c.get('elo'), 'q': round(statistics.mean(mine), 1),
                      **({'coach': ((cm or {}).get('coach') or {})[str(t['id'])][0]} if (((cm or {}).get('coach') or {}).get(str(t['id'])) or [None])[0] else {})})
    clubs.sort(key=lambda c: -c['q'])
    have = {c['id'] for c in clubs}
    fixtures = [[m[1], m[2], m[3], m[4]] for m in (cm_fx or {}).get('m', []) if m[3] in have and m[4] in have]
    # the league's own handbook (pipeline/pl_handbook.json, facts only): head coach where the API has none, ground
    # capacity, shirt sponsor and kit maker, last season's place, kick-off times and TV picks, the FA Cup's dates
    hb = load_handbook()
    if hb and hb.get('season') == season:
        for c in clubs:
            h = (hb.get('clubs') or {}).get(str(c['id'])) or {}
            if h.get('coach'):   # the handbook (Oct 2026) is fresher than the API's coach careers (still Guardiola, Slot)
                c['coach'] = h['coach']
            for k in ('cap', 'sponsor', 'kitm', 'last', 'att', 'full'):
                if h.get(k):
                    c[k] = h[k]
        ko = {(f[0], f[1], f[2]): f[3:] for f in hb.get('fixtures') or []}
        fixtures = [f + ([ko[(f[0], f[2], f[3])][0], ko[(f[0], f[2], f[3])][1]] if (f[0], f[2], f[3]) in ko else []) for f in fixtures]
    # Transfermarkt's staff pages: the head coach in post now (the game starts with today's coaches) and the backroom
    # staff by name; a club with nobody in post on Transfermarkt keeps the handbook's coach
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_facts.json'), encoding='utf-8') as f:
            _tm = json.load(f)
    except (OSError, ValueError):
        _tm = {}
    for c in clubs:
        k = (_tm.get('coaches') or {}).get(c['name'])
        if k and k.get('n'):
            c['coach'] = k['n']
            if k.get('until'):
                c['coach_until'] = k['until']
        st = (_tm.get('staff') or {}).get(c['name'])
        if st:
            c['staff'] = st
        mg = (_tm.get('mgmt') or {}).get(c['name'])
        if mg:
            c['mgmt'] = mg   # the people above the manager: president, chief executive, technical director, secretary...
    _cid = {c['name']: c['id'] for c in clubs}
    _pl = [{'id': l['id'], 'from': _cid[l['from']], 'to': _cid[l['to']]} for l in _tm.get('pl_loans') or [] if l['from'] in _cid and l['to'] in _cid]
    extra = {k: hb[k] for k in ('cup', 'rules', 'last_season') if hb and hb.get('season') == season and hb.get(k)}
    if _pl:
        extra['loans'] = _pl   # loans within the league: back to the parent club at the end of the season
    try:   # league facts from Transfermarkt (record champions and the like)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_facts.json'), encoding='utf-8') as f:
            lf = json.load(f).get('league')
        if lf:
            extra['league_facts'] = lf
    except (OSError, ValueError):
        pass
    try:   # FIFA's international windows (pipeline/fifa_calendar.json)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fifa_calendar.json'), encoding='utf-8') as f:
            extra['intl'] = json.load(f)['windows']
    except (OSError, ValueError, KeyError):
        pass
    try:   # national teams' market values by confederation (pipeline/tm_nations.json, Transfermarkt)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_nations.json'), encoding='utf-8') as f:
            extra['nations'] = json.load(f)['nations']
    except (OSError, ValueError, KeyError):
        pass
    # academy: a club's players that Transfermarkt's first-team list leaves out start the game in its reserves
    _cn = {c['id']: c['name'] for c in clubs}
    for x in out_players:
        sq = TM_SQUADS.get(_cn.get(x['club']))
        if sq and x['id'] not in sq:
            x['ac'] = 1
    _sec = build_second(out_players, today, season, people)
    if _sec:
        extra['second'] = _sec
    _lgs = {}
    for _k in LG_SPEC:
        try:
            _l = build_league(world, out_players, clubs, kits, alias, today, season, people, LG_SPEC[_k], lastseen=lastseen,
                              taken={x['id'] for L in _lgs.values() for x in L.get('players', []) + (L.get('second') or {}).get('players', [])})
            if _l:
                _lgs[_k] = _l
        except Exception as e:   # another league is an extra: the Premier League is built whatever happens here
            print(f'  {LG_SPEC[_k]["country"]} not built: {e!r}')
    if _lgs:
        for _L in _lgs.values():   # the other leagues' clubs get their staff pages too (Transfermarkt, by short or full name)
            for c in _L.get('clubs') or []:
                for _k, _f in (('staff', 'staff'), ('mgmt', 'mgmt')):
                    v = (_tm.get(_f) or {}).get(c.get('name')) or (_tm.get(_f) or {}).get(c.get('full'))
                    if v:
                        c[_k] = v
        extra['leagues'] = _lgs
    try:
        _eu = build_europe(world, out_players, clubs, kits, alias, today, people, lastseen=lastseen, other_lg={c['full']: c['id'] for L in _lgs.values() for c in L.get('clubs', [])})
        if _eu and _eu['comps']:
            extra['europe'] = _eu
        _cw = build_cwc(out_players + ((_eu or {}).get('players') or []) + [x for k, L in _lgs.items() if k != 'SRB' for x in L.get('players') or []], today, clubs, people)   # Serbia's players are no templates for the Club World Cup's (its pool as before Serbia was played)
        if _cw:
            extra['cwc'] = _cw
    except Exception:   # the cups are an extra: the league is built whatever happens here
        pass
    out = {'season': season, 'updated': today, 'league': 'Premier League', 'complete': len(clubs) == len(teams) and len(teams) >= 18,
           'attrs': ATTRS, 'clubs': clubs, 'players': out_players, 'fixtures': fixtures, **extra}
    apply_crests(out)
    apply_market(out)
    try:
        unify(out, world, people, squads, lastseen, season, today)
    except Exception as e:   # the old way stays if this fails
        import traceback; traceback.print_exc()
    fill_nat(out)
    tm_nat_names(out)
    apply_forms(out)
    return out


def tm_nat_names(o):
    # Transfermarkt's spelling of a country (Cote d'Ivoire, Korea, South) becomes the game's, wherever a player sits
    if isinstance(o, dict):
        for k in ('nat', 'nat2'):
            if isinstance(o.get(k), str) and o[k] in TM_NAT and ('n' in o or 'name' in o):
                o[k] = TM_NAT[o[k]]
        for v in o.values():
            tm_nat_names(v)
    elif isinstance(o, list):
        for v in o:
            tm_nat_names(v)


# ---- every player of the game modelled the same way: what the Premier League's players get (the Draft's overall where
# it rates him, else his season's rating, starts and minutes on the same fit; the season's numbers against the same
# norms; the learned PES shapes, his PES character), for every league, second tier, foreign club, Draft-world club and
# free agent. And the API's squads move a player the day his transfer shows, and bring in the new faces ----
_CTX = {}


def _zf(p, prim):
    norm, g = _CTX.get('norm') or {}, _GROUP[prim]
    def z(m):
        if not p or p.get(m) is None or (g, m) not in norm:
            return 0.0
        mu, sd = norm[(g, m)]
        return max(-2.5, min(2.5, (p[m] - mu) / sd)) * min(1, p['min'] / 1500)
    return z


def data_ovr(x, e, w, season):
    """What the API's data says of his level on the Premier League's scale, and how much to trust it (0-1): the Draft's
    rating, else his season's rating, starts and minutes on the Premier League's fit."""
    if w and w.get('ovr'):
        return ability(w), 1.0
    s = _stats(e, season, x.get('club')) if e else None
    p = _per90(s) if s else None
    coef = _CTX.get('coef')
    if coef and p and p['rt'] and p['min'] >= 200:
        return coef[0] + coef[1] * p['rt'] + coef[2] * p['share'] + coef[3] * math.log1p(p['min']), min(1, p['min'] / 1200)
    return None, 0.0


def club_levels(players, people, wp, season, base=None):
    """The Draft and the season ratings are on the Premier League's scale and run high for a man who stands out in a weaker
    league: within each club they set who is better than whom, around the club's own level (its players' Transfermarkt
    and Elo overalls, or base). Returns {id: overall}."""
    by, out = {}, {}
    for x in players:
        by.setdefault(x['club'], []).append(x)
    for cid, L in by.items():
        D = [(x, *data_ovr(x, people.get(str(x['id'])), wp.get(x['id']), season)) for x in L]
        D = [(x, d, k) for x, d, k in D if d is not None]
        if len(D) < 5:
            continue
        top = sorted(D, key=lambda t: -t[1])[:14]
        md = statistics.mean(d for _, d, _ in top)
        mp = base if base is not None else statistics.mean(sorted((x.get('ovr') or 60 for x in L), reverse=True)[:14])
        for x, d, k in D:
            o = mp + (d - md)
            out[x['id']] = k * o + (1 - k) * (x.get('ovr') or o)
    return out


def model_one(x, e, w, season, today, prior=None, gc=None, level=None):
    """x: a player of any section (id, club, prim, pos, ovr, age, ht...). Overall, attributes, ratings and style as the
    Premier League's are made; his overall stays as it was where neither the Draft nor a season of the API knows him."""
    pid = x['id']
    s = _stats(e, season, x.get('club')) if e else None
    p = _per90(s) if s else None
    o = level if level is not None else prior if prior is not None else x.get('ovr') or 60
    prim = x.get('prim') or 'CMF'
    if w and w.get('pos') and not x.get('pos'):
        x['pos'] = list(w['pos'])
    pl = x.get('pos') or [prim]
    if prim not in pl:
        pl = [prim] + pl
    ht = x.get('ht') or (e or {}).get('ht') or (w or {}).get('ht'); wt = x.get('wt') or (e or {}).get('wt')
    age = x.get('age') or age_of(e or {}, today)
    a, r, style = make_attrs(pid, prim, pl, o, ht, wt, age, _zf(p, prim), random.Random(f'cm-{pid}'), p)
    x.update({'ovr': r[prim], 'r': r, 'a': a, 'style': style, 'pos': pl})
    if ht and not x.get('ht'): x['ht'] = ht
    if wt and not x.get('wt'): x['wt'] = wt
    return x


def _val_of(ovr, age, pid):
    t = TM_FACTS.get(str(pid)) or {}
    if t.get('eur'):
        return round(t['eur'] / 1.17, 1) if t['eur'] >= 1.17 else round(max(.05, t['eur'] / 1.17), 2)
    return round(max(.2, 2 ** ((ovr - 70) / 4) * (1.4 if age <= 23 else .6 if age >= 31 else 1)), 1)


def unify(out, world, people, squads, lastseen, season, today):
    def _fx(n):
        if n and any(ch in n for ch in 'ÃÄÅÐÑ'):
            try: return n.encode('latin-1').decode('utf-8')
            except Exception: return n
        return n
    wp = {p['id']: p for p in (world or {}).get('players', [])}
    secs = []   # (clubs, players) of every section but the Premier League's, which is already made this way
    if out.get('second'): secs.append(out['second'])
    for L in (out.get('leagues') or {}).values():
        secs.append(L)
        if L.get('second'): secs.append(L['second'])
    for k in ('europe', 'cwc'):
        if out.get(k): secs.append(out[k])
    # the Draft world's other clubs (the European qualifiers and the rest): their own section, as the others
    have = {c['id'] for S_ in [out] + secs for c in S_.get('clubs') or []}
    wcl = [c for c in (world or {}).get('clubs', []) if c['id'] not in have and c.get('name') and c.get('ctry')]
    if wcl:
        wplayers = []
        for c in wcl:
            ids = (squads.get(str(c['id'])) or {}).get('p') or [p['id'] for p in wp.values() if p.get('club') == c['id']]
            base = 10.46 + .03644 * (c.get('elo') or 1300)   # the club's level from its UEFA Elo (fitted on the clubs both files have)
            for pid in ids:
                if not pid: continue
                e = people.get(str(pid)) or {}; w = wp.get(pid)
                if not (w or e.get('n')): continue
                s = _stats(e, season, c['id']); p = _per90(s) if s else None
                ls = (lastseen or {}).get(pid) or (lastseen or {}).get(str(pid)); gcx = (ls[2] if ls and len(ls) > 2 else None) or {}
                prim = (w or {}).get('prim') or (max(gcx.items(), key=lambda kv: kv[1])[0] if gcx else _rough_pos(e.get('sp'), p, e.get('ht'), e.get('no')))
                pl, sh = api_positions(prim, w, gcx)
                age = age_of(e, today) if e else ((w or {}).get('age') or 25)
                prior = (youth_ovr(age, base) if age <= 21 else base - 6) if not w else None
                x = {'id': pid, 'n': _fx((w or {}).get('name') or e.get('n')), 'nat': (w or {}).get('nat') or e.get('nat'), 'age': age, 'no': e.get('no') if e.get('no') is not None else (w or {}).get('no'),
                     'club': c['id'], 'prim': prim, 'pos': pl, **({'pc': sh} if sh else {}), 'eu': 1, 'wx': 1}
                x['ovr'] = prior if prior is not None else base
                x['_e'], x['_w'], x['_base'] = e, w, base
                wplayers.append(x)
        for c in wcl:
            L = [x for x in wplayers if x['club'] == c['id']]
            if not L: continue
            lv = club_levels(L, people, wp, season, base=L[0]['_base'])
            for x in L:
                e, w = x.pop('_e'), x.pop('_w'); x.pop('_base')
                model_one(x, e, w, season, today, level=lv.get(x['id']))
                x['val'] = _val_of(x['ovr'], x['age'], x['id'])
        cl = []
        for c in wcl:
            q14 = sorted((x['ovr'] for x in wplayers if x['club'] == c['id']), reverse=True)[:14]
            if len(q14) < 11: continue
            cl.append({'id': c['id'], 'name': c['name'], 'full': c['name'], 'ctry': c['ctry'], 'q': round(statistics.mean(q14), 1), 'eu': 1, 'wx': 1})
        keep = {c['id'] for c in cl}
        out['world'] = {'clubs': cl, 'players': [x for x in wplayers if x['club'] in keep]}
        secs.append(out['world'])
    def _keys(n, lookup=False):
        n = n.replace('´', '').replace('’', '').replace("'", '')
        for a_, b_ in (('ø', 'o'), ('Ø', 'O'), ('ð', 'd'), ('ł', 'l'), ('Ł', 'L'), ('ı', 'i'), ('æ', 'ae'), ('ß', 'ss'), ('đ', 'dj'), ('Đ', 'Dj')):
            n = n.replace(a_, b_)   # letters with no accent to strip
        t = [w for w in _fold(n).replace('.', ' ').split() if w]
        if not t:
            return set()
        k = {(t[0][0], w) for w in t[1:] if len(w) >= 3} | ({('', t[0])} if len(t) == 1 else set())
        if len(t) >= 3:   # a surname written in two words or as one ('Rao-Lisoa', 'Raolisoa')
            k.add((t[0][0], ''.join(t[1:])))
        if lookup and len(t) == 2 and len(t[0]) >= 3:   # looking up a new man: his names the other way round too ('Wei Xiangxin', 'Xiangxin Wei')
            k.add((t[1][0], t[0]))
        return k
    # clubs from Transfermarkt pages with ids of our own (Serbia's, a few English and French): their API team (found by
    # name for the crest, cm.json 'crest') stands for them, and each of their men is matched by name to the API's player
    # on that team's squad, whose seasons and Draft rating he then gets
    alias = {}
    for S_ in secs:
        for c in S_.get('clubs') or []:
            if c['id'] >= 100000 and c.get('crest'):
                alias[c['crest']] = c['id']
    pmap = {}
    for api_id, cid in alias.items():
        K = {}
        for apid in (squads.get(str(api_id)) or {}).get('p') or []:
            e = people.get(str(apid)) or {}
            for k in _keys(e.get('n') or ''): K.setdefault(k, apid)
        for S_ in secs:
            for x in S_.get('players') or []:
                if x['club'] == cid and str(x['id']) not in people:
                    hit = next((K[k] for k in _keys(x['n']) if k in K), None)
                    if hit: pmap[x['id']] = hit
    _pe = lambda x: people.get(str(pmap.get(x['id'], x['id'])))
    _pw = lambda x: wp.get(pmap.get(x['id'], x['id']))
    # everyone else in the sections: the same model on what the API knows of him
    for S_ in secs:
        if S_ is out.get('world'): continue
        lv = club_levels([{**x, 'id': pmap.get(x['id'], x['id'])} for x in S_.get('players') or []], people, wp, season)
        for x in S_.get('players') or []:
            # positions as the leagues' own: Transfermarkt's main one, the others from the draft game, else from his
            # starts in the line-ups held (twice or more); a second tier's page gives only the main one
            if len(x.get('pos') or []) <= 1 and x.get('prim'):
                ap = pmap.get(x['id'], x['id']); ls = (lastseen or {}).get(ap) or (lastseen or {}).get(str(ap))
                pl, sh = api_positions(x['prim'], _pw(x), (ls[2] if ls and len(ls) > 2 else None) or {})
                if len(pl) > 1:
                    x['pos'] = pl
                    if sh: x['pc'] = sh
            model_one(x, _pe(x), _pw(x), season, today, level=lv.get(pmap.get(x['id'], x['id'])))
    # transfers the API's squads show: a player of the game in another game club's fresh squad moves there; a new face in
    # a game club's squad joins it
    # one man, one club: a player listed twice (in two sections, or twice in one, as a world club and the league club he
    # has moved to) keeps his first place, the league sections before Europe, the Club World Cup and the world clubs
    _seen = set()
    for S_ in [out] + secs:
        L_ = S_.get('players') or []
        keep_ = [x for x in L_ if not (x['id'] in _seen or _seen.add(x['id']))]
        if len(keep_) != len(L_): S_['players'] = keep_
    allsec = [out] + secs
    where = {}
    for S_ in allsec:
        for x in S_.get('players') or []:
            where[x['id']] = (S_, x)
    club_sec = {c['id']: S_ for S_ in allsec for c in S_.get('clubs') or []}
    for x in list(where.values()):
        if x[1]['id'] in pmap: where[pmap[x[1]['id']]] = x   # the API's id of a man we know by our own
    fresh = {alias.get(int(t), int(t)): v for t, v in (squads or {}).items() if t.isdigit() and alias.get(int(t), int(t)) in club_sec and v.get('f') and (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(v['f'])).days <= 7}
    # the same man under another spelling ('V. Castellanos', 'Valentín Castellanos'; 'Edson Álvarez Velázquez'): a first
    # initial and a surname-like word in common at the club
    names = {}
    # a man out on loan is known at the club he is on loan at too (Liverpool's N'Guessan on Brest's list)
    cl_by = {}
    for S_ in allsec:
        for c in S_.get('clubs') or []:
            for nm in (c.get('name'), c.get('full')):
                if nm: cl_by.setdefault(_fold(nm), c['id'])
    for S_ in allsec:
        for x in S_.get('players') or []:
            for k in _keys(x['n']): names.setdefault((k, x['club']), x)
            lid = cl_by.get(_fold(x.get('lo') or '')) if x.get('lo') else None
            if lid:
                for k in _keys(x['n']): names.setdefault((k, lid), x)
    def _fix(n):
        if n and any(ch in n for ch in 'ÃÄÅÐÑ'):
            try: return n.encode('latin-1').decode('utf-8')
            except Exception: return n
        return n
    moved = added = 0
    for tid, v in sorted(fresh.items(), key=lambda kv: kv[1]['f']):
        for pid in v.get('p') or []:
            if not pid: continue
            if pid in where:
                S0, x = where[pid]
                if x['club'] == tid or x.get('lo'): continue   # out on loan already: the game brings him back in the summer
                old = fresh.get(x['club'])
                if old and old['f'] >= v['f'] and pid in (old.get('p') or []): continue   # his old club's list is as fresh and still has him
                S1 = club_sec[tid]
                if S1 is not S0:
                    S0['players'].remove(x); S1['players'].append(x); where[pid] = (S1, x)
                x['club'] = tid; x.pop('ac', None); x.pop('lo', None); x['jn'] = v['f']; moved += 1
                continue
            e = people.get(str(pid)) or {}
            if not e.get('n') or any((k, tid) in names for k in _keys(_fix(e['n']), lookup=True)): continue
            S1 = club_sec[tid]; w = wp.get(pid)
            s = _stats(e, season, tid); p = _per90(s) if s else None
            ls = (lastseen or {}).get(pid) or (lastseen or {}).get(str(pid)); gcx = (ls[2] if ls and len(ls) > 2 else None) or {}
            prim = (w or {}).get('prim') or (max(gcx.items(), key=lambda kv: kv[1])[0] if gcx else _rough_pos(e.get('sp'), p, e.get('ht'), e.get('no')))
            pl, sh = api_positions(prim, w, gcx)
            age = age_of(e, today); cq = next((c.get('q') for c in S1.get('clubs') or [] if c['id'] == tid), 70) or 70
            x = {'id': pid, 'n': _fix(e['n']), 'nat': e.get('nat'), 'age': age, **({'bd': e['bd'][:10]} if e.get('bd') else {}), 'no': e.get('no'), 'club': tid, 'prim': prim, 'pos': pl,
                 **({'pc': sh} if sh else {}), 'jn': v['f'], **({k: 1 for k in ('eu',) if S1 is out.get('europe') or S1 is out.get('world') or S1 is out.get('cwc')}),
                 **({'ch': 1} if S1.get('clubs') and S1['clubs'][0].get('second') else {})}
            pr = youth_ovr(age, cq) if age <= 21 else cq - 6
            d, k = data_ovr(x, e, w, season)
            if d is not None:   # his data against his new club's men who have data too
                mates = [(y, *data_ovr(y, people.get(str(y['id'])), wp.get(y['id']), season)) for y in S1['players'] if y['club'] == tid and y is not x]
                mates = [(y, dd) for y, dd, kk in mates if dd is not None]
                if len(mates) >= 5:
                    pr = k * (statistics.mean(y['ovr'] for y, _ in mates) + d - statistics.mean(dd for _, dd in mates)) + (1 - k) * pr
            model_one(x, e, w, season, today, prior=pr)
            x['val'] = _val_of(x['ovr'], age, pid)
            if age <= 19 and not (p and p['min'] >= 450): x['ac'] = 1   # a boy on the club's list with little senior football: its reserves
            S1['players'].append(x); where[pid] = (S1, x); added += 1
            for k in _keys(x['n']): names[(k, tid)] = x
    # cm_fixes.json for the clubs outside the Premier League (apply_fixes covers those): a player put in one of them, moved
    # there from wherever the game has him, or made from the API's record of him (or the entry) when the game lacks him
    for fx in load_fixes():
        tid = cl_by.get(_fold(fx.get('club') or ''))
        if not tid or tid not in club_sec or club_sec[tid] is out: continue
        pid = int(fx['id']) if fx.get('id') and str(fx['id']).lstrip('-').isdigit() else None
        if pid is None:
            n0 = _fold(fx.get('player'))
            pid = next((int(k) for k, e in people.items() if n0 and n0 == _fold(e.get('n'))), None)
        pos = fx.get('pos'); pos = TM_POS.get(str(pos).lower(), pos) if pos else None
        S1 = club_sec[tid]
        if pid in where:
            S0, x = where[pid]
            if x['club'] != tid:
                if S1 is not S0: S0['players'].remove(x); S1['players'].append(x); where[pid] = (S1, x)
                x['club'] = tid; x.pop('ac', None); moved += 1
        else:
            e = dict(people.get(str(pid)) or {}) if pid is not None else {}
            if not e: e = {'n': fx.get('player'), 'nat': fx.get('nat'), 'bd': fx.get('dob'), 'no': fx.get('no')}
            if pid is None: pid = -(int.from_bytes(_fold(fx.get('player')).encode()[:6].ljust(6, b'.'), 'big') % 10 ** 9)
            w = wp.get(pid); prim = pos or (w or {}).get('prim') or 'CMF'; pl, sh = api_positions(prim, w, {})
            if fx.get('dob'): e['bd'] = fx['dob']
            age = age_of(e, today); cq = next((c.get('q') for c in S1.get('clubs') or [] if c['id'] == tid), 70) or 70
            x = {'id': pid, 'n': fx.get('name') or _fix(e.get('n') or fx.get('player')), 'nat': e.get('nat') or fx.get('nat'), 'age': age, **({'bd': e['bd'][:10]} if e.get('bd') else {}),
                 'no': fx.get('no') or e.get('no'), 'club': tid, 'prim': prim, 'pos': pl, **({'pc': sh} if sh else {})}
            model_one(x, e, w, season, today, prior=youth_ovr(age, cq) if age <= 21 else cq - 6)
            x['val'] = _val_of(x['ovr'], age, pid)
            S1['players'].append(x); where[pid] = (S1, x); added += 1
        if pos and x.get('prim') != pos: x['prim'] = pos; x['pos'] = [pos] + [q for q in (x.get('pos') or []) if q != pos]
        if fx.get('lo'): x['lo'] = fx['lo']
        if fx.get('no') is not None: x['no'] = fx['no']
    # free agents: the same shapes on Transfermarkt's facts (no API id, no season)
    for i, f in enumerate(out.get('free_agents') or []):
        prim = f.get('pos') if f.get('pos') in POSITIONS else 'CMF'
        x = {'id': f'fa-{i}-{f.get("n")}', 'prim': prim, 'pos': [prim], 'ovr': f.get('ovr') or 60, 'age': f.get('age') or 27, 'ht': f.get('ht')}
        model_one(x, None, None, season, today)
        f['a'], f['r'], f['style'] = x['a'], x['r'], x['style']
        if x.get('wt'): f['wt'] = x['wt']
    # Transfermarkt's facts win in every section (values in euros, contract end years)
    for S_ in allsec:
        for x in S_.get('players') or []:
            t = TM_FACTS.get(str(x['id'])) or {}
            if t.get('eur'): x['val'] = round(t['eur'] / 1.17, 2 if t['eur'] < 1.17 else 1)
            if t.get('con'): x['cy'] = int(t['con'])
            # a player page's birth date, height, foot and main position, in the foreign sections too
            if t.get('dob'): x['bd'] = t['dob']; x['age'] = age_of({'bd': t['dob']}, today)
            if t.get('ht'): x['ht'] = t['ht']
            if t.get('ft'): x['ft'] = t['ft']
            if t.get('name'): x['n'] = t['name']   # the name Transfermarkt gives him, where the API's is short of it
            if t.get('nat') and (x.get('nat_guess') or not x.get('nat')):   # his citizenship from a squad page, where ours was only a guess
                x['nat'] = TM_NAT.get(t['nat'], t['nat']); x.pop('nat_guess', None)
            if t.get('pos') and x.get('prim') != t['pos']:
                x['prim'] = t['pos']; x['pos'] = [t['pos']] + [q for q in (x.get('pos') or []) if q != t['pos']]
    print(f'  every player modelled alike; {moved} moved and {added} new from the API squads')


# ---- coaches and referees from the API (data/cache/coaches.json, the fixtures' referees and line-ups' coaches) ----
REF_LG = {'Premier League': 'ENG', 'Championship': 'ENG', 'FA Cup': 'ENG', 'Ligue 1': 'FRA', 'Ligue 2': 'FRA', 'Serie A': 'ITA', 'Serie B': 'ITA',
          'La Liga': 'ESP', 'Segunda División': 'ESP', 'Bundesliga': 'GER', '2. Bundesliga': 'GER', 'Super Liga': 'SRB', 'Prva Liga': 'SRB'}


def _dmy(s):
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', s or '')
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else ''


def apply_staff_api(out, coaches, fx, lu, today):
    """Each club's head coach: the newest of Transfermarkt's (with its date), the API's coach list (his start) and the
    coach in the club's latest line-up, so a change shows as soon as either source has it. Every current coach's
    nationality, birth date, career (clubs and years) and trophies in out['coaches']; the real referees of each country
    with their cards per game in out['refs']."""
    T = (coaches or {}).get('t') or {}; TR = (coaches or {}).get('tr') or {}
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_facts.json'), encoding='utf-8') as f:
            tmc = json.load(f).get('coaches') or {}
    except (OSError, ValueError):
        tmc = {}
    last_lu = {}
    for fid, f in (fx or {}).items():
        for side in ('h', 'a'):
            tid = f.get(side); L = (lu or {}).get(fid) or {}
            c = (L.get(str(tid)) or {}).get('c') if isinstance(L.get(str(tid)), dict) else None
            if c and f['d'] > last_lu.get(tid, ('',))[0]:
                last_lu[tid] = (f['d'], c)
    secs = [out]
    for k in ('second', 'europe', 'cwc', 'world'):
        if out.get(k): secs.append(out[k])
    for L in (out.get('leagues') or {}).values():
        secs.append(L)
        if L.get('second'): secs.append(L['second'])
    info = {}
    sur = lambda n: _fold(n).replace('.', ' ').split()[-1] if n and _fold(n).split() else ''
    # the same surname, also where a letter got lost on the way ('Hoeneß' read as 'Hoeneb' in a line-up)
    same = lambda a, b: a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)))
    # one man under two spellings: either name's surname among the other's words ('Xavier García Pimienta' and the API's
    # 'Javier Garcia Pimienta Francisco', whose last word is his first name)
    toks = lambda n: _fold(n or '').replace('.', ' ').split()
    same_man = lambda a, b: bool(a and b) and (same(sur(a), sur(b)) or (len(sur(a)) >= 4 and sur(a) in toks(b)) or (len(sur(b)) >= 4 and sur(b) in toks(a)))
    for S_ in secs:
        for c in S_.get('clubs') or []:
            tid = c['crest'] if c['id'] >= 100000 and c.get('crest') else c['id']; x = T.get(str(tid)) or {}   # a club of ours by its API team
            now = [k for k in x.get('c') or [] if any(j[0] == tid and not j[3] for j in k['car'])]
            api = max(now, key=lambda k: max((j[2] or '') for j in k['car'] if j[0] == tid)) if now else None
            api_d = max((j[2] or '') for j in api['car'] if j[0] == tid) if api else ''
            tm = tmc.get(c.get('name')) or tmc.get(c.get('full')) or {}
            best = (_dmy(tm.get('since')) if tm.get('n') else '', tm.get('n')) if tm.get('n') else ('', c.get('coach'))
            cands = [best]
            if api: cands.append((api_d, api['n']))
            if tid in last_lu:
                d, n = last_lu[tid]   # the line-up's short name ('A. Slot') to the full one where the list has him
                full = next((k['n'] for k in x.get('c') or [] if same(sur(k['n']), sur(n))), None)
                cands.append((d, full or n))
            if c.get('vacant'):   # nobody in post: only a new man (not the one who left) fills the job
                cands = [t for t in cands[1:] if t[1] and not same(sur(t[1]), sur(c.get('gone') or ''))]
                gone = c.pop('gone', None)
                if not cands:
                    c['coach'] = None
                    continue
                c.pop('vacant', None)
            else:
                c.pop('gone', None)
            d, n = max(cands, key=lambda t: t[0] or '')
            if n and (not c.get('coach') or (d and not same_man(n, c.get('coach')) and d > (best[0] or ''))):
                c['coach'] = n; c.pop('coach_until', None) if n != tm.get('n') else None
            k = next((k for k in x.get('c') or [] if c.get('coach') and same_man(k['n'], c['coach'])), None)
            if k:
                car = [[j[1], (j[2] or '')[:4], (j[3] or '')[:4]] for j in sorted(k['car'], key=lambda j: j[2] or '') if j[1]]
                tr = (TR.get(str(k['id'])) or {}).get('l') or []
                info[c['coach']] = {**({'nat': k['nat']} if k.get('nat') else {}), **({'bd': k['bd']} if k.get('bd') else {}), 'car': car,
                                    **({'tr': [t for t in tr if t[3] == 'Winner']} if tr else {})}
    out['coaches'] = info
    R = {}
    for f in (fx or {}).values():
        n = f.get('ref'); k = REF_LG.get(f.get('lg') or '')
        if not n or not k or f.get('yc') is None: continue
        r = R.setdefault(k, {}).setdefault(n, [0, 0, 0]); r[0] += 1; r[1] += f['yc']; r[2] += f.get('rc') or 0
    out['refs'] = {k: [[n, g, round(y / g, 2), round(rc / g, 2)] for n, (g, y, rc) in sorted(L.items(), key=lambda kv: -kv[1][0]) if g >= 3] for k, L in R.items()}
    out['refs'] = {k: v for k, v in out['refs'].items() if len(v) >= 6}


FORM_LAST = 10   # matches: a club's usual shape is the one it used most in its last ten with a known formation


def apply_forms(cmd, cache_dir=None):
    """Each club's usual formation from the API line-ups ('form', e.g. '4-2-3-1', with 'form_n': [times used, of matches]),
    and its shape in game positions, line by line from the back ('shape'). The last ten matches with a formation, so it is
    the current coach's way of playing in all but the first weeks after a change. Clubs without line-ups get nothing (the
    game then picks the shape that suits the squad)."""
    import json as _json
    from collections import Counter
    d = cache_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'cache')
    try:
        with open(os.path.join(d, 'lineups.json'), encoding='utf-8') as fh:
            lu = _json.load(fh)
        with open(os.path.join(d, 'fixtures.json'), encoding='utf-8') as fh:
            fx = _json.load(fh)
    except (OSError, ValueError):
        return
    try:
        from update import slot_code
    except Exception:
        return
    seen = {}
    for fid, f in fx.items():
        L = lu.get(fid)
        if not L or not f.get('d'):
            continue
        for t in (f.get('h'), f.get('a')):
            side = L.get(str(t)) or {}
            form = side.get('f') or ''
            if form and sum(int(x) for x in form.split('-') if x.isdigit()) == 10:
                seen.setdefault(t, []).append((f['d'], form))
    for c in game_clubs(cmd):
        got = sorted(seen.get(c.get('id')) or [], reverse=True)[:FORM_LAST]
        if len(got) < 3:
            continue
        cnt = Counter(x[1] for x in got)
        top = max(cnt.values())
        form = next(x[1] for x in got if cnt[x[1]] == top)   # a tie goes to the one used most recently
        lines = [int(x) for x in form.split('-')]
        rows = [' '.join(slot_code(form, f'{i + 2}:{k}', 'M') or 'CMF' for k in range(1, n + 1)) for i, n in enumerate(lines)]
        c['form'], c['form_n'], c['shape'] = form, [top, len(got)], rows


def game_clubs(cmd):
    """Every club the manager game shows: the leagues and their second tiers, the European cups, the Club World Cup."""
    out = list(cmd.get('clubs') or []) + list((cmd.get('second') or {}).get('clubs') or [])
    for L in (cmd.get('leagues') or {}).values():
        out += list(L.get('clubs') or []) + list((L.get('second') or {}).get('clubs') or [])
    out += list((cmd.get('europe') or {}).get('clubs') or []) + list((cmd.get('cwc') or {}).get('clubs') or [])
    return out


NAT_OF_CTRY = {'ALB': 'Albania', 'AND': 'Andorra', 'ARM': 'Armenia', 'AUT': 'Austria', 'AZE': 'Azerbaijan', 'BEL': 'Belgium', 'BIH': 'Bosnia-Herzegovina',
               'BUL': 'Bulgaria', 'CRO': 'Croatia', 'CYP': 'Cyprus', 'CZE': 'Czech Republic', 'DEN': 'Denmark', 'ENG': 'England', 'ESP': 'Spain', 'FIN': 'Finland',
               'FRA': 'France', 'GEO': 'Georgia', 'GER': 'Germany', 'GIB': 'Gibraltar', 'GRE': 'Greece', 'HUN': 'Hungary', 'ISR': 'Israel', 'ITA': 'Italy',
               'KAZ': 'Kazakhstan', 'LTU': 'Lithuania', 'LVA': 'Latvia', 'NED': 'Netherlands', 'NOR': 'Norway', 'POL': 'Poland', 'POR': 'Portugal', 'ROU': 'Romania',
               'SCO': 'Scotland', 'SLO': 'Slovenia', 'SRB': 'Serbia', 'SUI': 'Switzerland', 'SVK': 'Slovakia', 'SWE': 'Sweden', 'TUR': 'Turkey', 'UKR': 'Ukraine', 'WAL': 'Wales'}
WELSH_CLUBS = {'Cardiff City', 'Swansea City', 'Wrexham', 'Newport County'}


def fill_nat(cmd):
    """A player whose nationality no source gives (Transfermarkt, the API) gets the country he plays in (Nikola, 24.11.2026):
    England for the English leagues (Wales for the Welsh clubs in them), the league's country elsewhere, the club's country
    for the European and Club World Cup sides. Marked nat_guess, so a real nationality from a later page replaces it."""
    where = {}
    for c in (cmd.get('clubs') or []) + ((cmd.get('second') or {}).get('clubs') or []):
        where[c['id']] = 'Wales' if c.get('name') in WELSH_CLUBS else 'England'
    for k, L in (cmd.get('leagues') or {}).items():
        for c in (L.get('clubs') or []) + ((L.get('second') or {}).get('clubs') or []):
            where[c['id']] = NAT_OF_CTRY.get(c.get('ctry') or k, NAT_OF_CTRY.get(k))
    for c in ((cmd.get('europe') or {}).get('clubs') or []):
        where.setdefault(c['id'], NAT_OF_CTRY.get(c.get('ctry')))
    for c in ((cmd.get('cwc') or {}).get('clubs') or []):   # the Club World Cup's sides: the country in the API's spelling
        k = c.get('ctry'); k = k[0] if isinstance(k, list) else k
        if k:
            where.setdefault(c['id'], {'South-Korea': 'Korea Republic', 'USA': 'USA'}.get(k, k.replace('-', ' ')))
    lists = [cmd.get('players') or [], (cmd.get('second') or {}).get('players') or [], (cmd.get('europe') or {}).get('players') or [], (cmd.get('cwc') or {}).get('players') or []]
    for L in (cmd.get('leagues') or {}).values():
        lists += [L.get('players') or [], (L.get('second') or {}).get('players') or []]
    for L in lists:
        for p in L:
            if not p.get('nat') and where.get(p.get('club')):
                p['nat'] = where[p['club']]
                p['nat_guess'] = 1


def apply_market(cmd):
    """Transfermarkt and Wikipedia pages Nikola supplied (pipeline/tm_market.json): the head coach in post now where a league's
    own source has none (the game starts with today's coaches and squads; None: nobody in post, the club starts looking), the
    players without a club and the managers out of work now, the national teams' coaches who left after the World Cup, and
    the World's Best Club and National Team Coach awards. A free agent's ability is
    derived from his value and age (the same fit as the Championship's squads): Transfermarkt gives no ability."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_market.json'), encoding='utf-8') as f:
            m = json.load(f)
    except (OSError, ValueError):
        return
    groups = {'PL': cmd.get('clubs') or [], 'CH': (cmd.get('second') or {}).get('clubs') or []}
    for k, L in (cmd.get('leagues') or {}).items():
        groups[k] = L.get('clubs') or []
        groups[k + '2'] = (L.get('second') or {}).get('clubs') or []
    for k, sc in (m.get('coaches') or {}).items():
        by = {c['name']: c for c in groups.get(k, [])}
        for name, coach in sc.items():
            if name in by:
                if coach is None and by[name].get('coach'):
                    by[name]['gone'] = by[name]['coach']   # who left: the API's line-ups still name him for a while
                by[name]['coach'] = coach
                by[name].pop('coach_until', None)
                if coach is None:
                    by[name]['vacant'] = 1
    fa = []
    for p in m.get('free_agents') or []:
        q = dict(p)
        a = min(p['age'], 34)
        q['ovr'] = round(max(48.0, min(84.0, 53.0082 + 2.6189 * math.log2(max(p.get('eur') or .05, .025)) + .3482 * a + .0074 * a * a)), 1)
        fa.append(q)
    cmd['free_agents'] = fa
    cmd['managers_free'] = m.get('managers') or []
    cmd['nt_departures'] = m.get('nt_departures') or []
    # every national team's coach today (pipeline/nt_coaches.json, from Wikipedia's list of current managers): name,
    # nationality, appointment; 'vac' where nobody is in post, 'care' for a caretaker
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nt_coaches.json'), encoding='utf-8') as fh:
            ntc = json.load(fh).get('coaches') or {}
        cmd['nt_coaches'] = {k: {x: v[x] for x in ('n', 'nat', 'since', 'vac', 'care') if v.get(x)} for k, v in ntc.items()}
    except (OSError, ValueError):
        pass
    cmd['coach_awards'] = m.get('awards') or {}


def apply_crests(cmd):
    """A club with an id of our own (one from Transfermarkt pages: Serbia's, Laval) wears the crest of its API team, found
    once by name and country in the data workflow (data/cache/crest_ids.json): 'crest' is that team's id."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'cache', 'crest_ids.json'), encoding='utf-8') as f:
            ids = json.load(f)
    except (OSError, ValueError):
        return
    for c in game_clubs(cmd):
        v = (ids.get(str(c['id'])) or {}).get('api')
        if v:
            c['crest'] = v


# ---- the Championship, played in the background (Transfermarkt squad pages; ratings from value, age and position) ----
CH_IDS = {'Watford FC': 38, 'Wolverhampton Wanderers': 39, 'Southampton FC': 41, 'Cardiff City': 43, 'Burnley FC': 44,
          'West Ham United': 48, 'Birmingham City': 54, 'Bristol City': 56, 'Millwall FC': 58, 'Preston North End': 59,
          'West Bromwich Albion': 60, 'Sheffield United': 62, 'Blackburn Rovers': 67, 'Derby County': 69,
          'Middlesbrough FC': 70, 'Norwich City': 71, 'Queens Park Rangers': 72, 'Stoke City': 75, 'Swansea City': 76}
CH_SHORT = {'Wolverhampton Wanderers': 'Wolves', 'West Bromwich Albion': 'West Brom', 'Queens Park Rangers': 'QPR',
            'Sheffield United': 'Sheffield Utd', 'Preston North End': 'Preston', 'Wrexham AFC': 'Wrexham'}
CH_KIT = {'West Ham United': ['#7A263A', '#1BB1E7'], 'Wolverhampton Wanderers': ['#FDB913', '#231F20'], 'Middlesbrough FC': ['#E11B22', '#FFFFFF'],
          'Southampton FC': ['#D71920', '#FFFFFF'], 'Burnley FC': ['#6C1D45', '#99D6EA'], 'Swansea City': ['#FFFFFF', '#121212'],
          'Sheffield United': ['#EE2737', '#FFFFFF'], 'Norwich City': ['#FFF200', '#00A650'], 'Stoke City': ['#E03A3E', '#FFFFFF'],
          'Wrexham AFC': ['#D71920', '#FFFFFF'], 'Birmingham City': ['#0000FF', '#FFFFFF'], 'Watford FC': ['#FBEE23', '#ED2127'],
          'Millwall FC': ['#001D5E', '#FFFFFF'], 'West Bromwich Albion': ['#122F67', '#FFFFFF'], 'Bristol City': ['#E21A23', '#FFFFFF'],
          'Derby County': ['#FFFFFF', '#000000'], 'Queens Park Rangers': ['#1D5BA4', '#FFFFFF'], 'Preston North End': ['#FFFFFF', '#131F53'],
          'Charlton Athletic': ['#D4021D', '#FFFFFF'], 'Portsmouth FC': ['#001489', '#FFFFFF'], 'Blackburn Rovers': ['#009EE0', '#FFFFFF'],
          'Bolton Wanderers': ['#FFFFFF', '#263C7E'], 'Cardiff City': ['#0070B5', '#FFFFFF'], 'Lincoln City': ['#E21C23', '#FFFFFF']}
CH_POS = {'Goalkeeper': 'GK', 'Centre-Back': 'CB', 'Left-Back': 'LB', 'Right-Back': 'RB', 'Defensive Midfield': 'DMF',
          'Central Midfield': 'CMF', 'Attacking Midfield': 'AMF', 'Left Winger': 'LWF', 'Right Winger': 'RWF',
          'Centre-Forward': 'CF', 'Left Midfield': 'LMF', 'Right Midfield': 'RMF', 'Second Striker': 'CF', 'Striker': 'CF', 'Midfielder': 'CMF'}
GK_KEYS = ('ga', 'gc', 'gl', 'gr', 'gh')


def _solve(A, b):
    n = len(b); M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c])); M[c], M[piv] = M[piv], M[c]
        for r in range(n):
            if r != c and M[c][c]:
                f = M[r][c] / M[c][c]; M[r] = [x - f * y for x, y in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] if M[i][i] else 0 for i in range(n)]


def _join(x, t):
    """When and where from a player came to his club (Transfermarkt's Joined and Signed from), with the 2026/27 fee:
    a number in euros (millions), or 'loan' / 'free'."""
    if t.get('jn'):
        x['jn'] = t['jn']
    if t.get('fr') and t.get('fr') != '-':
        x['fr'] = t['fr']
    fee = t.get('fee') or ''
    if fee.startswith('€'):
        x['tf'] = round(float(fee[1:-1]) * (0.001 if fee.endswith('K') else 1), 2)
    elif 'loan' in fee:
        x['tf'] = 'loan'
    elif 'free' in fee:
        x['tf'] = 'free'


def _value_fit(out_players):
    """Overall on Transfermarkt value: a fit of the league's own players (overall on log value, age, age squared,
    keeper). Returns (feats, coef) or None."""
    feats = lambda eur, age, gk: [1, math.log(max(eur, .05)), age - 26, (age - 26) ** 2, 1 if gk else 0]
    X, Y = [], []
    for x in out_players:
        t = TM_FACTS.get(str(x['id'])) or {}
        if t.get('eur') and not x.get('ac') and x.get('age'):
            X.append(feats(t['eur'], x['age'], x['prim'] == 'GK')); Y.append(x['ovr'])
    if len(X) < 50:
        return None
    k = len(X[0]); A = [[sum(r[i] * r[j] for r in X) for j in range(k)] for i in range(k)]; b = [sum(r[i] * y for r, y in zip(X, Y)) for i in range(k)]
    return feats, _solve(A, b)


_DS_CACHE = {}
def _dob_sur(people, name, dob, skip):
    """The API's man for a Transfermarkt name that is spelled another way ('Chris Mepham' and 'Christopher Mepham'):
    the same birth date and the same surname, and only one such man."""
    if not dob or not people:
        return None
    k = id(people)
    if k not in _DS_CACHE:
        ix = {}
        for kk, e in people.items():
            if e.get('bd'):
                ix.setdefault((e['bd'], (_fold(e.get('n') or '').split() or [''])[-1]), []).append(int(kk))
        _DS_CACHE.clear(); _DS_CACHE[k] = ix
    sur = (_fold(name).split() or [''])[-1]
    c = [x for x in _DS_CACHE[k].get((dob, sur), []) if not skip(x)]
    return c[0] if len(c) == 1 else None

def build_second(out_players, today, season, people, src=None, ids=None, short=None, kitmap=None, name='Championship', have_extra=(), ctry='ENG', id_base=3000000, strict=False):
    """A second tier in the background (the Championship by default): clubs and players from Transfermarkt's squad pages
    (pipeline/tm_championship.json). A player's overall comes from a fit of the league's own players (overall on log
    value, age, keeper); his attributes follow a league player of his position and level, moved by the difference.
    Ids: the API's where the name and age match, else a stable one of our own."""
    if src is None:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_championship.json'), encoding='utf-8') as f:
                src = json.load(f)
        except (OSError, ValueError):
            return None
    ids = CH_IDS if ids is None else ids
    kitmap = CH_KIT if kitmap is None else kitmap
    fit = _value_fit(out_players)
    if not fit:
        return None
    feats, coef = fit
    by_pos = {}
    for x in out_players:
        if x.get('a') and x.get('r'):
            by_pos.setdefault(x['prim'], []).append(x)
    have = {x['id'] for x in out_players} | set(have_extra); have_nm = {(_fold(x['n']), x.get('bd')) for x in out_players}
    loaned = {_fold(x['n']) for x in out_players if x.get('lo')}   # the league's own players out on loan: already there
    pidx = {}
    for kk, e in people.items():
        pidx.setdefault(_fold(e.get('n') or ''), []).append((int(kk), e))
    clubs, players, used = [], [], set()
    FV, TV = {}, {}   # each man's value-fit level and club; each club's total value (EUR m)
    for k_i, (cname, c) in enumerate(sorted(src.get('clubs', {}).items())):
        cid = ids.get(cname) or 990001 + sum(ord(ch) for ch in cname) % 9000
        ovrs = []
        for p in c.get('players', []):
            if (_fold(p['n']), p['dob']) in have_nm or _fold(p['n']) in loaned:
                continue   # a league club's player out on loan here: he is his club's already
            age = age_of({'bd': p['dob']}, today); prim = CH_POS.get(p['pos'], 'CMF'); gk = prim == 'GK'
            pid = None
            for cand, e in pidx.get(_fold(p['n']), []):
                if cand not in have and cand not in used and (not strict or not e.get('bd') or e['bd'] == p['dob']) and (not e.get('age') or abs((e.get('age') or age) - age) <= 2):   # strict (Serbia): a namesake born on another day is someone else
                    pid = cand; break
            if pid is None:
                pid = _dob_sur(people, p['n'], p.get('dob'), lambda x: x in have or x in used)
            if pid is None:
                pid = -(id_base + int.from_bytes(f"{p['n']}|{p['dob']}".encode(), 'little') % 900000)
            if pid in have or pid in used:
                continue
            used.add(pid)
            eur = p.get('eur') or .1
            fvp = sum(cf * v for cf, v in zip(coef, feats(eur, min(age, 33), gk)))
            ovr = int(round(min(84, max(50, fvp))))   # a first guess: set again below on his club's level, as in the first tiers
            pool = by_pos.get(prim) or by_pos.get('CMF')
            pool = [x for x in pool if x.get('ht')] or pool   # a player added by hand without a height is no template
            tpl = min(pool, key=lambda x: (abs(x['ovr'] - ovr), x['id']))
            rr = random.Random(pid); drop = tpl['ovr'] - ovr
            a = {kk: max(40, min(99, int(round(v - drop * (1 if (kk in GK_KEYS) == gk else .6) + (rr.random() - .5) * 6)))) for kk, v in tpl['a'].items()}
            r = {kk: max(30, min(99, v - drop)) for kk, v in tpl['r'].items()}; r[prim] = ovr
            val = round(eur / 1.17, 1) if eur >= 1.17 else round(max(.05, eur / 1.17), 2)
            # height and weight his own (the page's, else the API's in unify), never the template's
            players.append({'id': pid, 'n': p['n'], 'nat': p['nat'], 'age': age, 'bd': p['dob'], 'no': p.get('no'), 'club': cid, 'prim': prim,
                            'pos': [prim], **({'ht': p['ht']} if p.get('ht') else {}), 'ovr': ovr, 'r': r, 'a': a, 'style': tpl.get('style'),
                            'val': val, 'ch': 1, **({'ft': p['ft']} if p.get('ft') else {}), **({'cy': p['con']} if p.get('con') else {})})
            _join(players[-1], p)
            FV[pid] = (fvp, cid); TV[cid] = TV.get(cid, 0) + eur
            ovrs.append(ovr)
        q = round(statistics.mean(sorted(ovrs, reverse=True)[:14]), 1) if ovrs else 65
        clubs.append({'id': cid, 'name': short[cname] if short and cname in short else CH_SHORT.get(cname, re.sub(r' (FC|AFC|City)$', '', cname) if cname not in ('Stoke City', 'Bristol City', 'Cardiff City', 'Swansea City', 'Norwich City', 'Lincoln City', 'Birmingham City') else cname),
                      'full': cname, 'venue': c.get('stadium'), 'cap': c.get('cap'), 'kit': kitmap.get(cname, ['#444444', '#FFFFFF']),
                      'q': q, 'coach': c.get('coach'), 'second': 1, 'ctry': ctry, **({'res': c['res']} if c.get('res') else {})})
    # the same rule as the first tiers: the club's level from its squad's value (log scale, the league's mean level at the
    # league's mean value), and each man above or below it by his own value against his club's best fourteen
    by = {}
    for pid, (fvp, cid) in FV.items():
        by.setdefault(cid, []).append(fvp)
    tops = {cid: statistics.mean(sorted(L, reverse=True)[:14]) for cid, L in by.items() if L}
    lv = {cid: math.log(max(.5, TV.get(cid) or .5)) for cid in tops}
    if len(tops) >= 5:
        mq, ml = statistics.mean(tops.values()), statistics.mean(lv.values())
        qclub = {cid: mq + .8 * 6.7 * (lv[cid] - ml) for cid in tops}
        for x in players:
            fvp, cid = FV[x['id']]
            o = int(round(max(45, min(93, qclub[cid] + max(-16, fvp - tops[cid]) + (random.Random(x['id']).random() - .5) * 2))))
            d = o - x['ovr']; x['ovr'] = o; x['r'] = {kk: max(30, min(99, v + d)) for kk, v in x['r'].items()}; x['r'][x['prim']] = o
        for c in clubs:
            L = [x['ovr'] for x in players if x['club'] == c['id']]
            if L: c['q'] = round(statistics.mean(sorted(L, reverse=True)[:14]), 1)
    return {'name': name, 'clubs': clubs, 'players': players}



# ---- France: Ligue 1 (playable beside the Premier League) and Ligue 2 in the background ----
FR_KIT = {'Paris FC': ['#1D2C4C', '#C8A96A'], 'ESTAC Troyes': ['#0055A4', '#FFFFFF'], 'Le Mans FC': ['#E30613', '#F6D300'],
          'Grenoble Foot 38': ['#0055A4', '#FFFFFF'], 'AS Saint-Étienne': ['#00A650', '#FFFFFF'], 'Stade Lavallois': ['#F58220', '#111111'],
          'FC Annecy': ['#E30613', '#FFFFFF'], 'Rodez AF': ['#E30613', '#F6D300'], 'USL Dunkerque': ['#0055A4', '#FFFFFF'],
          'AS Nancy-Lorraine': ['#E30613', '#FFFFFF'], 'Red Star FC': ['#00A650', '#FFFFFF'], 'Clermont Foot 63': ['#7A1E30', '#0055A4'],
          'Pau FC': ['#F6D300', '#0055A4']}
FR_CODE = {'Paris Saint-Germain': 'PSG', 'LOSC Lille': 'LIL', 'Paris FC': 'PFC', 'Olympique Marseille': 'OM', 'Olympique Lyon': 'OL',
           'OGC Nice': 'NIC', 'AS Monaco': 'ASM', 'Stade Rennais FC': 'REN', 'Stade Brestois 29': 'BRE', 'FC Lorient': 'LOR',
           'RC Lens': 'LEN', 'FC Toulouse': 'TFC', 'RC Strasbourg Alsace': 'STR', 'AJ Auxerre': 'AJA', 'Le Mans FC': 'LMF',
           'Angers SCO': 'ANG', 'ESTAC Troyes': 'ETR', 'Le Havre AC': 'HAC'}


IT_KIT = {'Inter Milan': ['#0068A8', '#000000'], 'Juventus FC': ['#FFFFFF', '#000000'], 'AC Milan': ['#FB090B', '#000000'], 'AS Roma': ['#8E1F2F', '#F0BC42'],
          'SS Lazio': ['#87D8F7', '#FFFFFF'], 'SSC Napoli': ['#12A0D7', '#FFFFFF'], 'Atalanta BC': ['#1E71B8', '#000000'], 'ACF Fiorentina': ['#482E92', '#FFFFFF'],
          'Bologna FC 1909': ['#A21C26', '#1A2F48'], 'Como 1907': ['#003DA5', '#FFFFFF'], 'Torino FC': ['#8A1E03', '#FFFFFF'], 'Genoa CFC': ['#A71930', '#002147'],
          'Udinese Calcio': ['#FFFFFF', '#000000'], 'Cagliari Calcio': ['#A6192E', '#002B5C'], 'Parma Calcio 1913': ['#FFFFFF', '#FFD200'], 'Venezia FC': ['#000000', '#F37021'],
          'Frosinone Calcio': ['#FFD200', '#0047AB'], 'AC Monza': ['#E2001A', '#FFFFFF'], 'US Lecce': ['#FFD700', '#E2001A'], 'US Sassuolo': ['#00A752', '#000000'],
          'Pisa Sporting Club': ['#000000', '#0047AB'], 'Palermo FC': ['#F5A9C6', '#000000'], 'US Cremonese': ['#A6192E', '#9EA2A2'], 'Hellas Verona': ['#002F6C', '#FFD100'],
          'UC Sampdoria': ['#1B5497', '#FFFFFF'], 'Modena FC': ['#FFD200', '#0047AB'], 'Mantova 1911': ['#FFFFFF', '#E2001A'], 'US Avellino 1912': ['#00843D', '#FFFFFF'],
          'FC Südtirol': ['#E2001A', '#FFFFFF'], 'Cesena FC': ['#FFFFFF', '#000000'], 'Calcio Padova': ['#FFFFFF', '#E2001A'], 'FC Empoli': ['#0055A4', '#FFFFFF'],
          'Carrarese Calcio 1908': ['#FFD200', '#0047AB'], 'US Catanzaro': ['#FFD200', '#A6192E'], 'Benevento Calcio': ['#FFD200', '#E2001A'],
          'SS Juve Stabia': ['#FFD200', '#0047AB'], 'Ascoli Calcio': ['#000000', '#FFFFFF'], 'LR Vicenza': ['#E2001A', '#FFFFFF'], 'SS Arezzo': ['#8A1538', '#FFFFFF'],
          'Virtus Entella': ['#41B6E6', '#FFFFFF']}
IT_CODE = {'Inter Milan': 'INT', 'Juventus FC': 'JUV', 'AC Milan': 'MIL', 'AS Roma': 'ROM', 'SS Lazio': 'LAZ', 'SSC Napoli': 'NAP', 'Atalanta BC': 'ATA',
           'ACF Fiorentina': 'FIO', 'Bologna FC 1909': 'BOL', 'Como 1907': 'COM', 'Torino FC': 'TOR', 'Genoa CFC': 'GEN', 'Udinese Calcio': 'UDI',
           'Cagliari Calcio': 'CAG', 'Parma Calcio 1913': 'PAR', 'Venezia FC': 'VEN', 'Frosinone Calcio': 'FRO', 'AC Monza': 'MON', 'US Lecce': 'LEC', 'US Sassuolo': 'SAS'}
ES_KIT = {'Real Madrid': ['#FFFFFF', '#FEBE10'], 'FC Barcelona': ['#A50044', '#004D98'], 'Atlético de Madrid': ['#CB3524', '#FFFFFF'], 'Villarreal CF': ['#FFE667', '#005187'],
          'Real Sociedad': ['#0067B1', '#FFFFFF'], 'Real Betis Balompié': ['#00954C', '#FFFFFF'], 'Athletic Bilbao': ['#EE2523', '#FFFFFF'], 'Celta de Vigo': ['#8AC3EE', '#FFFFFF'],
          'Sevilla FC': ['#FFFFFF', '#D4021D'], 'Valencia CF': ['#FFFFFF', '#000000'], 'RCD Espanyol Barcelona': ['#007FC8', '#FFFFFF'], 'Getafe CF': ['#005999', '#FFFFFF'],
          'CA Osasuna': ['#D91A21', '#0A346F'], 'Rayo Vallecano': ['#FFFFFF', '#E53027'], 'Deportivo Alavés': ['#0761AF', '#FFFFFF'], 'Levante UD': ['#B4053F', '#004F9F'],
          'Elche CF': ['#FFFFFF', '#05642C'], 'Deportivo A Coruña': ['#0052A5', '#FFFFFF'], 'Racing Santander': ['#FFFFFF', '#00A650'], 'Málaga CF': ['#87CEEB', '#FFFFFF'],
          'RCD Mallorca': ['#E20613', '#000000'], 'Girona FC': ['#CD2534', '#FFFFFF'], 'Real Oviedo': ['#0055A4', '#FFFFFF'], 'UD Almería': ['#EE1119', '#FFFFFF'],
          'UD Las Palmas': ['#FFE400', '#0047AB'], 'CD Castellón': ['#000000', '#FFFFFF'], 'Burgos CF': ['#FFFFFF', '#000000'], 'SD Eibar': ['#A6192E', '#0047AB'],
          'Sporting Gijón': ['#E2001A', '#FFFFFF'], 'Córdoba CF': ['#FFFFFF', '#009639'], 'AD Ceuta FC': ['#FFFFFF', '#000000'], 'Albacete Balompié': ['#FFFFFF', '#E2001A'],
          'FC Andorra': ['#1A2F6E', '#E2001A'], 'Granada CF': ['#E2001A', '#FFFFFF'], 'Real Sociedad B': ['#0067B1', '#FFFFFF'], 'CD Leganés': ['#FFFFFF', '#0047AB'],
          'Real Valladolid CF': ['#5B2C83', '#FFFFFF'], 'Cádiz CF': ['#FFE400', '#0047AB'], 'CD Tenerife': ['#FFFFFF', '#0047AB'], 'CD Eldense': ['#0047AB', '#E2001A'],
          'CE Sabadell FC': ['#0099DA', '#FFFFFF'], 'RC Celta Fortuna': ['#8AC3EE', '#FFFFFF']}
ES_CODE = {'Real Madrid': 'RMA', 'FC Barcelona': 'BAR', 'Atlético de Madrid': 'ATM', 'Villarreal CF': 'VIL', 'Real Sociedad': 'RSO', 'Real Betis Balompié': 'BET',
           'Athletic Bilbao': 'ATH', 'Celta de Vigo': 'CEL', 'Sevilla FC': 'SEV', 'Valencia CF': 'VAL', 'RCD Espanyol Barcelona': 'ESP', 'Getafe CF': 'GET',
           'CA Osasuna': 'OSA', 'Rayo Vallecano': 'RAY', 'Deportivo Alavés': 'ALA', 'Levante UD': 'LEV', 'Elche CF': 'ELC', 'Deportivo A Coruña': 'DEP',
           'Racing Santander': 'RAC', 'Málaga CF': 'MAL'}
GE_KIT = {'FC Bayern Munich': ['#DC052D', '#FFFFFF'], 'Borussia Dortmund': ['#FDE100', '#111111'], 'Bayer 04 Leverkusen': ['#E32221', '#111111'], 'RB Leipzig': ['#FFFFFF', '#DD0741'],
          'VfB Stuttgart': ['#FFFFFF', '#E32219'], 'Eintracht Frankfurt': ['#111111', '#E1000F'], 'TSG 1899 Hoffenheim': ['#1C63B7', '#FFFFFF'], 'SC Freiburg': ['#E2001A', '#FFFFFF'],
          'FC Augsburg': ['#BA3733', '#FFFFFF'], '1.FSV Mainz 05': ['#C3141E', '#FFFFFF'], '1.FC Köln': ['#FFFFFF', '#ED1C24'], 'Hamburger SV': ['#FFFFFF', '#0A3F86'],
          'Borussia Mönchengladbach': ['#FFFFFF', '#111111'], 'SV Werder Bremen': ['#1D9053', '#FFFFFF'], '1.FC Union Berlin': ['#D4011D', '#FFFFFF'], 'FC Schalke 04': ['#004D9D', '#FFFFFF'],
          'SV 07 Elversberg': ['#FFFFFF', '#111111'], 'SC Paderborn 07': ['#005CA9', '#111111'], 'VfL Wolfsburg': ['#65B32E', '#FFFFFF'], '1.FC Nuremberg': ['#AD1732', '#FFFFFF'],
          'FC St. Pauli': ['#5C3A21', '#FFFFFF'], 'Karlsruher SC': ['#00559E', '#FFFFFF'], '1.FC Kaiserslautern': ['#E2001A', '#FFFFFF'], '1.FC Heidenheim 1846': ['#E2001A', '#003D7C'],
          'Holstein Kiel': ['#00539F', '#FFFFFF'], 'Hertha BSC': ['#005CA9', '#FFFFFF'], 'Hannover 96': ['#C7001E', '#111111'], '1.FC Magdeburg': ['#0059A2', '#FFFFFF'],
          'VfL Bochum': ['#005CA9', '#FFFFFF'], 'SV Darmstadt 98': ['#004E9E', '#FFFFFF'], 'SpVgg Greuther Fürth': ['#009A44', '#FFFFFF'], 'SG Dynamo Dresden': ['#FFDD00', '#111111'],
          'Eintracht Braunschweig': ['#FFDD00', '#0047AB'], 'Arminia Bielefeld': ['#005CA9', '#111111'], 'FC Energie Cottbus': ['#E2001A', '#FFFFFF'], 'VfL Osnabrück': ['#5B2C83', '#FFFFFF']}
GE_CODE = {'FC Bayern Munich': 'FCB', 'Borussia Dortmund': 'BVB', 'Bayer 04 Leverkusen': 'B04', 'RB Leipzig': 'RBL', 'VfB Stuttgart': 'VFB', 'Eintracht Frankfurt': 'SGE',
           'TSG 1899 Hoffenheim': 'TSG', 'SC Freiburg': 'SCF', 'FC Augsburg': 'FCA', '1.FSV Mainz 05': 'M05', '1.FC Köln': 'KOE', 'Hamburger SV': 'HSV',
           'Borussia Mönchengladbach': 'BMG', 'SV Werder Bremen': 'SVW', '1.FC Union Berlin': 'FCU', 'FC Schalke 04': 'S04', 'SV 07 Elversberg': 'SVE', 'SC Paderborn 07': 'SCP'}
# each playable league beside the Premier League: its Transfermarkt file, names, kits and codes, id range for players the API lacks
# Serbia: the Super liga and the Prva liga (pipeline/tm_superliga.json keeps the clubs as lists, as Transfermarkt shows
# them; _srb_src turns them into the shape build_league reads). Ids: the API's where the club has one, else ours from
# 12000001 on. Kit colours are approximate (no Transfermarkt page gives them).
SR_IDS = {'Red Star Belgrade': 598, 'FK Partizan Belgrade': 573, 'FK Vojvodina Novi Sad': 702, 'FK Cukaricki': 2656, 'FK Zeleznicar Pancevo': 12360,
          'FK Radnicki 1923 Kragujevac': 2644, 'FK Novi Pazar': 2643, 'FK Radnicki Nis': 2254, 'FK TSC Backa Topola': 2646,
          'OFK Beograd': 12000001, 'FK IMT Belgrad': 12000002, 'FK Radnik Surdulica': 12000003, 'FK Mladost Lucani': 12000004, 'FK Macva Sabac': 12000005,
          'FK Zemun': 12000006, 'FK Napredak Krusevac': 12000007, 'FK Javor-Matis Ivanjica': 12000008, 'Graficar Belgrad': 12000009,
          'FK Spartak Subotica': 12000010, 'FK Smederevo 1924': 12000011, 'FK Vozdovac': 12000012, 'FK Loznica': 12000013, 'OFK Vrsac': 12000014,
          'FK Borac 1926 Cacak': 12000015, 'FK Jedinstvo Ub': 12000016, 'FK Bor 1919': 12000017, 'FK Dubocica Leskovac': 12000018,
          'FK Proleter 023 Zrenjanin': 12000019, 'FK Teleoptik Zemun': 12000020, 'FK Metalac Gornji Milanovac': 12000021}
SR_SHORT = {'Red Star Belgrade': 'Crvena Zvezda', 'FK Partizan Belgrade': 'Partizan', 'FK Vojvodina Novi Sad': 'Vojvodina', 'OFK Beograd': 'OFK Beograd',
            'FK Zeleznicar Pancevo': 'Železničar', 'FK Cukaricki': 'Čukarički', 'FK Novi Pazar': 'Novi Pazar', 'FK IMT Belgrad': 'IMT',
            'FK Radnik Surdulica': 'Radnik', 'FK Radnicki Nis': 'Radnički Niš', 'FK Radnicki 1923 Kragujevac': 'Radnički 1923', 'FK Mladost Lucani': 'Mladost',
            'FK Macva Sabac': 'Mačva', 'FK Zemun': 'Zemun', 'FK TSC Backa Topola': 'TSC', 'FK Napredak Krusevac': 'Napredak', 'FK Javor-Matis Ivanjica': 'Javor',
            'Graficar Belgrad': 'Grafičar', 'FK Spartak Subotica': 'Spartak', 'FK Smederevo 1924': 'Smederevo', 'FK Vozdovac': 'Voždovac', 'FK Loznica': 'Loznica',
            'OFK Vrsac': 'Vršac', 'FK Borac 1926 Cacak': 'Borac', 'FK Jedinstvo Ub': 'Jedinstvo Ub', 'FK Bor 1919': 'Bor', 'FK Dubocica Leskovac': 'Dubočica',
            'FK Proleter 023 Zrenjanin': 'Proleter', 'FK Teleoptik Zemun': 'Teleoptik', 'FK Metalac Gornji Milanovac': 'Metalac'}
SR_KIT = {'Red Star Belgrade': ['#E30613', '#FFFFFF'], 'FK Partizan Belgrade': ['#111111', '#FFFFFF'], 'FK Vojvodina Novi Sad': ['#E30613', '#FFFFFF'],
          'OFK Beograd': ['#0055A4', '#FFFFFF'], 'FK Zeleznicar Pancevo': ['#1C3F94', '#FFFFFF'], 'FK Cukaricki': ['#FFFFFF', '#111111'],
          'FK Novi Pazar': ['#C8102E', '#FFFFFF'], 'FK IMT Belgrad': ['#004B93', '#FFFFFF'], 'FK Radnik Surdulica': ['#0033A0', '#FFFFFF'],
          'FK Radnicki Nis': ['#E30613', '#FFFFFF'], 'FK Radnicki 1923 Kragujevac': ['#D7141A', '#FFFFFF'], 'FK Mladost Lucani': ['#D50032', '#FFFFFF'],
          'FK Macva Sabac': ['#007A33', '#FFFFFF'], 'FK Zemun': ['#0050A0', '#FFFFFF'], 'FK TSC Backa Topola': ['#0057B8', '#FFFFFF'],
          'FK Napredak Krusevac': ['#C8102E', '#FFFFFF'], 'FK Javor-Matis Ivanjica': ['#003399', '#FFFFFF'], 'Graficar Belgrad': ['#C8102E', '#FFFFFF'],
          'FK Spartak Subotica': ['#1E4D9B', '#FFFFFF'], 'FK Smederevo 1924': ['#C8102E', '#FFFFFF'], 'FK Teleoptik Zemun': ['#111111', '#FFFFFF'],
          'FK Proleter 023 Zrenjanin': ['#C8102E', '#FFFFFF'], 'FK Borac 1926 Cacak': ['#C8102E', '#FFFFFF']}
SR_CODE = {'Red Star Belgrade': 'CZV', 'FK Partizan Belgrade': 'PAR', 'FK Vojvodina Novi Sad': 'VOJ', 'OFK Beograd': 'OFK', 'FK Zeleznicar Pancevo': 'ZEL',
           'FK Cukaricki': 'CUK', 'FK Novi Pazar': 'NPA', 'FK IMT Belgrad': 'IMT', 'FK Radnik Surdulica': 'RAD', 'FK Radnicki Nis': 'RNI',
           'FK Radnicki 1923 Kragujevac': 'RKG', 'FK Mladost Lucani': 'MLA', 'FK Macva Sabac': 'MAC', 'FK Zemun': 'ZEM'}


def _srb_src(src):
    """tm_superliga.json in build_league's shape: the clubs by full name with tier, id, short name, stadium, coach (the one
    in charge now: the game starts with today's coaches), value and last season's place where known (Red Star champions,
    Zemun and Macva promoted)."""
    f = src.get('facts') or {}
    clubs = {}
    for tier, rows in ((1, src.get('clubs') or []), (2, src.get('second_clubs') or [])):
        for c in rows:
            full = c['name']
            clubs[full] = {'tier': tier, 'id': SR_IDS.get(full), 'short': SR_SHORT.get(full, full), 'venue': c.get('venue'), 'cap': c.get('cap'),
                           'value': c.get('value'), 'coach': c.get('coach_now'),
                           **({'last': 1} if full == f.get('reigning') and tier == 1 else {'last': 'promoted'} if full in (f.get('promoted') or []) else {})}
    return {**src, 'clubs': clubs, 'facts': {**f, 'record_titles': f.get('record_titles')}}


LG_SPEC = {'FRA': {'file': 'tm_ligue1.json', 'ctry': 'FRA', 'country': 'France', 'league': 'Ligue 1', 'second': 'Ligue 2', 'kit': FR_KIT, 'code': FR_CODE, 'n': 18, 'id_base': 4000000},
           'ITA': {'file': 'tm_seriea.json', 'ctry': 'ITA', 'country': 'Italy', 'league': 'Serie A', 'second': 'Serie B', 'kit': IT_KIT, 'code': IT_CODE, 'n': 20, 'id_base': 6000000},
           'ESP': {'file': 'tm_laliga.json', 'ctry': 'ESP', 'country': 'Spain', 'league': 'LaLiga', 'second': 'LaLiga2', 'kit': ES_KIT, 'code': ES_CODE, 'n': 20, 'id_base': 8000000},
           'GER': {'file': 'tm_bundesliga.json', 'ctry': 'GER', 'country': 'Germany', 'league': 'Bundesliga', 'second': '2. Bundesliga', 'kit': GE_KIT, 'code': GE_CODE, 'n': 18, 'id_base': 10000000},
           'SRB': {'file': 'tm_superliga.json', 'ctry': 'SRB', 'country': 'Serbia', 'league': 'Super liga Srbije', 'second': 'Prva liga Srbije', 'kit': SR_KIT, 'code': SR_CODE, 'n': 14, 'id_base': 12000000,
                   'shape': _srb_src, 'adj': -3.5, 'fit_values': True, 'no_draft': True, 'strict_ids': True}}   # adj: Elo taken down by the league's strength, as for Serbia's clubs in the European cups (EU_LEAGUE_ADJ)


def _elo_q(clubs):
    """The league's clubs' strength on their Elo (a straight line through the Premier League's own clubs)."""
    pts = [(c['elo'], c['q']) for c in clubs if c.get('elo') and c.get('q')]
    if len(pts) < 6:
        return None
    mx = statistics.mean(e for e, _ in pts); my = statistics.mean(q for _, q in pts)
    slope = sum((e - mx) * (q - my) for e, q in pts) / max(1e-9, sum((e - mx) ** 2 for e, _ in pts)); icpt = my - slope * mx
    return lambda elo: round(max(62, min(90, icpt + slope * elo)), 1)


def build_france(world, out_players, clubs, kits, alias, today, season, people):
    return build_league(world, out_players, clubs, kits, alias, today, season, people, LG_SPEC['FRA'])


def build_league(world, out_players, clubs, kits, alias, today, season, people, spec, lastseen=None, taken=()):
    """Ligue 1 as a league of its own: the 18 clubs (pipeline/tm_ligue1.json: stadium, coach, the fixture list), their
    Transfermarkt squads (pipeline/tm_squads.json) and Ligue 2 behind them. A club's strength is France's level from Elo,
    spread within it by Transfermarkt's team values; a player's overall is his club's level moved by his value and age
    (the Premier League's own fit), his attributes those of a league player of his position and level. Ids: the API's
    where the name matches, else a stable one of our own."""
    base = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(base, spec['file']), encoding='utf-8') as f:
            src = json.load(f)
        with open(os.path.join(base, 'tm_squads.json'), encoding='utf-8') as f:
            TMS = json.load(f).get('clubs') or {}
    except (OSError, ValueError):
        return None
    if spec.get('shape'):
        src = spec['shape'](src)
    try:
        with open(os.path.join(base, 'tm_values.json'), encoding='utf-8') as f:
            vals = ((json.load(f).get('leagues') or {}).get(spec['ctry']) or {}).get('clubs') or {}
    except (OSError, ValueError):
        vals = {}
    q_of, fit = _elo_q(clubs), _value_fit(out_players)
    if not q_of or not fit:
        return None
    feats, coef = fit
    welo = {c['id']: c for c in (world or {}).get('clubs', [])}
    by_pos = {}
    for x in out_players:
        if x.get('a') and x.get('r'):
            by_pos.setdefault(x['prim'], []).append(x)
    have = {x['id'] for x in out_players}
    loaned = {_fold(x['n']) for x in out_players if x.get('lo')}
    pidx = {}
    for kk, e in (people or {}).items():
        pidx.setdefault(_fold(e.get('n') or ''), []).append((int(kk), e))
        if e.get('sq'):
            pidx.setdefault(_fold(e['sq']), []).append((int(kk), e))
    top = {full: c for full, c in src['clubs'].items() if c['tier'] == 1}
    # strength: France's level from Elo (the clubs that have one), spread by team value
    eq = {full: q_of(welo[c['id']]['elo']) + spec.get('adj', 0) for full, c in top.items() if c.get('id') in welo and welo[c['id']].get('elo')}
    have_v = [f for f in top if vals.get(f)]
    mq = statistics.mean(eq[f] for f in eq if f in have_v) if any(f in have_v for f in eq) else 76
    ml = statistics.mean(math.log(vals[f]) for f in eq if f in have_v) if any(f in have_v for f in eq) else 0
    qclub = {f: round(mq + .8 * 6.7 * (math.log(vals[f]) - ml), 1) if f in have_v else eq.get(f, 74) for f in top}
    both = [f for f in eq if f in have_v]
    if spec.get('fit_values') and len(both) >= 5:
        # a league whose values one club dwarfs (Serbia: Red Star near three times Partizan): the line from value to strength is
        # the league's own, fitted on its clubs that have an Elo, so each of those stays near its Elo level
        xs = [math.log(vals[f]) for f in both]; mx2 = statistics.mean(xs); my2 = statistics.mean(eq[f] for f in both)
        b2 = sum((x - mx2) * (eq[f] - my2) for x, f in zip(xs, both)) / max(1e-9, sum((x - mx2) ** 2 for x in xs))
        qclub = {f: round(my2 + b2 * (math.log(vals[f]) - mx2), 1) if f in have_v else eq.get(f, 74) for f in top}
    # the API side, as for the Premier League: the draft game's player (his long-run level and performance, his
    # positions and how his starts split over them), else his starts by position in the line-ups held
    wby = {}
    for p in (world or {}).get('players', []):
        wby.setdefault(p.get('club'), []).append(p)
    lun = {}   # the line-ups' names by team ("K. Tani"): an API id for a player the draft game does not rank
    try:
        _lu = json.load(open(os.path.join(base, '..', 'data', 'cache', 'lineups.json'), encoding='utf-8'))
        for v in _lu.values():
            for tid, side in (v or {}).items():
                for x in (side or {}).get('xi') or []:
                    if x and len(x) > 2 and x[2]:
                        lun.setdefault(int(tid), {})[x[0]] = x[2]
    except (OSError, ValueError):
        pass
    out_clubs, players, used = [], [], set()
    for full, c in sorted(top.items()):
        cid = c['id'] or 980001 + sum(ord(ch) for ch in full) % 9000
        wname = (welo.get(cid) or {}).get('name')
        kit = next((kits[k] for k in (wname, c['short'], full, alias.get(c['short'], '')) if k and k in kits), None) or spec['kit'].get(full, ['#444444', '#FFFFFF'])
        sq = []
        for t in (TMS.get(full) or {}).get('players', []):
            if _fold(t['n']) in loaned:
                continue   # a Premier League club's player out on loan here: he is his club's
            age = age_of({'bd': t['dob']}, today); pid = None; w = None
            wn = {_fold(p['name']): p for p in wby.get(c.get('id'), []) if p['id'] not in used and p['id'] not in have}
            w = wn.get(_fold(t['n']))
            if not w:   # spelt differently (a second surname, a short name): the surname of one in the other's name, a close age
                tw = re.split(r'[ -]', _fold(t['n']))
                w = next((p for nm, p in wn.items() if (not p.get('age') or abs(p['age'] - age) <= 2)
                          and any(len(x) >= 4 and x in ws for x, ws in ((tw[-1], re.split(r'[ -]', nm)), (re.split(r'[ -]', nm)[-1], tw)))), None)
            if w:
                pid = w['id']
            for cand, e in ([] if pid else pidx.get(_fold(t['n']), [])):
                if cand not in used and cand not in have and (e.get('bd') == t['dob'] or (not e.get('bd') and abs((e.get('age') or age) - age) <= 2)):
                    pid = cand; break
            if pid is None and c.get('id') in lun:   # same surname and initial, one such man only
                tw = _fold(t['n']).split(); ini = tw[0][:1] if len(tw) > 1 else ''
                cands = [k for k, nm in lun[c['id']].items() if k not in used and k not in have
                         and _fold(nm).split()[-1:] == tw[-1:] and (not ini or not re.match(r'^\w\.', nm) or _fold(nm)[:1] == ini)]
                if len(cands) == 1:
                    pid = cands[0]
            if pid is None:   # the same names in the other order ("Kim Ye-geon" and "Ye-geon Kim"), a close age
                ts = sorted(w2 for w2 in re.split(r'[ -]', _fold(t['n'])) if w2)
                same = lambda nm: _fold(nm or '') != _fold(t['n']) and sorted(w2 for w2 in re.split(r'[ -]', _fold(nm or '')) if w2) == ts
                pid = next((k for k, nm in (lun.get(c.get('id')) or {}).items() if k not in used and k not in have and same(nm)), None)
                if pid is None:
                    pid = next((int(kk) for kk, e in (people or {}).items() if int(kk) not in used and int(kk) not in have and (same(e.get('n')) or same(e.get('sq')))
                                and (e.get('bd') == t['dob'] if e.get('bd') and t.get('dob') else not e.get('age') or abs(e['age'] - age) <= 2)), None)
            if pid is None:
                pid = _dob_sur(people, t['n'], t.get('dob'), lambda x: x in used or x in have)
            if pid is None:
                pid = -(spec['id_base'] + int.from_bytes(f"{t['n']}|{t['dob']}".encode(), 'little') % 900000)
            if pid in have or pid in used:
                continue
            used.add(pid); sq.append((pid, t, age, w))
        if len(sq) < 14:
            continue
        fv = {pid: sum(cf * v for cf, v in zip(coef, feats(t.get('eur') or .1, min(age, 33), CH_POS.get(t['pos']) == 'GK'))) for pid, t, age, w in sq}
        mean_top = statistics.mean(sorted(fv.values(), reverse=True)[:14])
        ovrs = []
        for pid, t, age, w in sq:
            prim = CH_POS.get(t['pos'], 'CMF'); rr = random.Random(pid)
            if w and w.get('lvl') is not None and w.get('ovr') and not spec.get('no_draft'):
                ovr = int(round(max(45, min(93, ability(w)))))   # the draft game's rating, as for the Premier League's players (not in a weaker league, where it runs high: there the club's level and his value, as in the European cups)
            else:
                ovr = int(round(max(45, min(93, qclub[full] + max(-16, fv[pid] - mean_top) + (rr.random() - .5) * 2))))
            # positions: Transfermarkt's is his main one; the others from the draft game, else from his starts (twice or more)
            pl, _sh = api_positions(prim, w, ((lastseen or {}).get(pid) or [None, None, {}])[2])
            e = next((e for cand, e in pidx.get(_fold(t['n']), []) if cand == pid), {})
            ht, wt = t.get('ht') or e.get('ht'), e.get('wt')
            a, r, style = make_attrs(pid, prim, pl, ovr, ht, wt, age, lambda m: 0.0, random.Random(f"cm-{pid}"))
            eur = t.get('eur')
            val = (round(eur / 1.17, 1) if eur >= 1.17 else round(max(.05, eur / 1.17), 2)) if eur else round(max(.3, 2 ** ((ovr - 70) / 4)), 1)
            x = {'id': pid, 'n': t['n'], 'nat': TM_NAT.get(t.get('nat'), t.get('nat')), 'age': age, 'bd': t['dob'], 'no': t.get('no'), 'club': cid, 'prim': prim, 'pos': pl,
                 'ht': ht or 180, 'wt': wt or 75, 'ovr': ovr, 'r': r, 'a': a, 'style': style, 'val': val,
                 **({'pc': _sh} if _sh else {}),
                 **({'nt': 1} if w and w.get('nt') else {}),
                 **({'ft': t['ft']} if t.get('ft') else {}), **({'cy': t['con']} if t.get('con') else {})}
            _join(x, t)
            players.append(x); ovrs.append(ovr)
        last = c.get('last')
        out_clubs.append({'id': cid, 'name': c['short'], 'full': full, 'code': spec['code'].get(full, c['short'][:3].upper()), 'venue': c.get('venue'), 'cap': c.get('cap'),
                          'kit': kit, **({'elo': welo[cid]['elo']} if cid in welo and welo[cid].get('elo') else {}),
                          'q': round(statistics.mean(sorted(ovrs, reverse=True)[:14]), 1), 'coach': c.get('coach'), 'ctry': spec['ctry'],
                          'last': 'promoted' if last == 'promoted' else ({'pos': last} if last else None)})
    if len(out_clubs) < spec['n']:
        return None
    ids = {c['full']: c['id'] for c in out_clubs}
    fixtures = [[d, f'Regular Season - {r}', ids[h], ids[a]] + x for d, r, h, a, *x in src.get('fixtures', []) if h in ids and a in ids]
    # the second tier (Ligue 2), as the Championship is built
    have_nb = {(_fold(x['n']), x.get('bd')) for x in players}   # a player Transfermarkt lists at a top-flight club and at its feeder (Red Star and Graficar): the top flight's
    l2 = {full: {'players': [t for t in (TMS.get(full) or {}).get('players', []) if (_fold(t['n']), t['dob']) not in have_nb], 'stadium': c.get('venue'), 'cap': c.get('cap'), 'coach': c.get('coach'),
                 **({'res': src['clubs'][c['res']]['id']} if c.get('res') in src['clubs'] else {})}   # a reserve team: never promoted
          for full, c in src['clubs'].items() if c['tier'] == 2 and TMS.get(full)}
    sec = build_second(out_players, today, season, people, src={'clubs': l2}, ids={f: c['id'] for f, c in src['clubs'].items() if c.get('id')},
                       short={f: c['short'] for f, c in src['clubs'].items()}, kitmap={**{f: kits[c['short']] for f, c in src['clubs'].items() if c['short'] in kits}, **spec['kit']},
                       name=src.get('second') or spec['second'], have_extra=used | {x['id'] for x in players} | (set(taken) if spec.get('strict_ids') else set()), ctry=spec['ctry'], id_base=spec['id_base'] + 1000000,
                       strict=bool(spec.get('strict_ids')))   # strict_ids (Serbia): no id another league already holds, no namesake with another birth date
    facts = src.get('facts') or {}
    champ = ids.get(facts.get('reigning'))
    return {'league': src.get('league') or spec['league'], 'ctry': spec['ctry'], 'country': spec['country'], 'clubs': out_clubs, 'players': players, 'fixtures': fixtures,
            'cup': src.get('cup'), 'last_season': {'champion': champ},
            'league_facts': {'reigning': facts.get('reigning'), 'cup_winner': facts.get('cup_winner'), 'record_champion': facts.get('record_champion'),
                             'record_titles': facts.get('record_titles'), 'shield_winner': facts.get('shield_winner'),
                             **({'shield_pair': [ids[x] for x in facts['shield_pair']]} if all(x in ids for x in facts.get('shield_pair') or [None]) else {}),
                             **({'ff_four': [ids[x] for x in facts['ff_four']]} if all(x in ids for x in facts.get('ff_four') or [None]) else {})},
            **({'second': sec} if sec else {})}

# ---- the European cups, played beside the league (pipeline/tm_europe.json; foreign squads from the draft game's data) ----
EU_ALIAS = {'Paris Saint-Germain': 'Paris', 'Borussia Dortmund': 'B. Dortmund', 'FC Bayern Munich': 'Bayern München',
            'Manchester United': 'Man Utd', 'Manchester City': 'Man City', 'Viking FK': 'Viking', 'Atlético de Madrid': 'Atleti',
            'Sabah FK': 'Sabah', 'SK Slavia Prague': 'Slavia Praha', 'AC Milan': 'Milan', 'Red Star Belgrade': 'Crvena Zvezda'}
EU_IDS = {'Iberia 1999 Tbilisi': 3502}   # clubs the draft game does not rank (squad from their recent line-ups)
EU_SHORT = {'Iberia 1999 Tbilisi': 'Iberia 1999'}
EU_CTRY = {3502: 'GEO'}
_GRID_POS = {'G': 'GK', 'D': 'CB', 'M': 'CMF', 'F': 'CF'}
# Elo flatters a club that wins a weak league at a canter: its strength is taken down by how strong its league is
# (UEFA's country ranking, in four bands; the big five as the league's clubs, on whose Elo the scale is fitted)
EU_LEAGUE_ADJ = {**{c: 0 for c in ('ENG', 'ESP', 'ITA', 'GER', 'FRA')}, **{c: -2.5 for c in ('POR', 'NED', 'BEL')},
                 **{c: -3.5 for c in ('TUR', 'CZE', 'GRE', 'AUT', 'SUI', 'NOR', 'DEN', 'SCO', 'POL', 'CRO', 'SRB', 'ISR', 'UKR', 'SWE', 'CYP')}}


def build_europe(world, out_players, clubs, kits, alias, today, people=None, other_lg=None, lastseen=None):
    """The season's three European cups: the clubs and the league-phase schedule from Transfermarkt (no results: the
    game replays the season), the foreign squads from the draft game's players. A foreign club's strength comes from its
    Elo, on the scale of the league's clubs (fitted on the league clubs that have both); its players spread around that
    by the draft game's own rating, and each gets the attributes of a league player of his position and level."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_europe.json'), encoding='utf-8') as f:
            src = json.load(f)
    except (OSError, ValueError):
        return None
    if not world or not world.get('clubs'):
        return None
    fold = lambda s: re.sub(r'[^a-z0-9]', '', _fold(s or ''))
    wc = {}
    for c in world['clubs']:
        wc.setdefault(fold(c['name']), c)
    lg = {c['id']: c for c in clubs}
    lg_name = {fold(c['name']): c['id'] for c in clubs}
    pts = [(c['elo'], c['q']) for c in clubs if c.get('elo') and c.get('q')]
    if len(pts) < 6:
        return None
    mx = statistics.mean(e for e, _ in pts); my = statistics.mean(q for _, q in pts)
    slope = sum((e - mx) * (q - my) for e, q in pts) / max(1e-9, sum((e - mx) ** 2 for e, _ in pts)); icpt = my - slope * mx
    q_of = lambda elo: round(max(62, min(90, icpt + slope * elo)), 1)
    by_club = {}
    for p in world.get('players', []):
        by_club.setdefault(p['club'], []).append(p)
    by_pos = {}
    for x in out_players:
        if x.get('a') and x.get('r'):
            by_pos.setdefault(x['prim'], []).append(x)
    have = {x['id'] for x in out_players}
    # Transfermarkt's own squad list of a club (pipeline/tm_squads.json) replaces the API's: who is there, position,
    # birth date, nationality, number and value; the spread within the squad follows value and age (the league's fit)
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_squads.json'), encoding='utf-8') as f:
            TMS = json.load(f).get('clubs') or {}
    except (OSError, ValueError):
        TMS = {}
    vfit = _value_fit(out_players) if TMS else None
    loaned = {_fold(x['n']) for x in out_players if x.get('lo')}
    pidx = {}
    for kk, e in (people or {}).items():
        pidx.setdefault(_fold(e.get('n') or ''), []).append((int(kk), e))
        if e.get('sq'):
            pidx.setdefault(_fold(e['sq']), []).append((int(kk), e))
    def from_tm(full, raw, isw=False):
        sq, used = [], set()
        rn = {}
        for p in raw:
            rn.setdefault(_fold(p.get('name') or p.get('n') or ''), p)
        exact = {rn[_fold(t['n'])]['id'] for t in TMS[full]['players'] if _fold(t['n']) in rn}
        for t in TMS[full]['players']:
            if _fold(t['n']) in loaned:
                continue   # one of the league's own players, out on loan here
            age = age_of({'bd': t['dob']}, today); pid = None
            hit = rn.get(_fold(t['n']))
            if not hit:   # the API spells him differently (Illia / Ilya, a second surname): the surname of one is in the other's name, a close age
                tw = re.split(r'[ -]', _fold(t['n']))
                hit = next((p for nm, p in rn.items() if p['id'] not in used and p['id'] not in exact and (not p.get('age') or abs(p['age'] - age) <= 2)
                            and any(len(w) >= 4 and w in ws for w, ws in ((tw[-1], re.split(r'[ -]', nm)), (re.split(r'[ -]', nm)[-1], tw)))), None)
            if hit:
                pid = hit['id']
            else:
                for cand, e in pidx.get(_fold(t['n']), []):
                    if cand not in used and (e.get('bd') == t['dob'] or (not e.get('bd') and abs((e.get('age') or age) - age) <= 2)):
                        pid = cand; break
            if pid is None:
                pid = -(4000000 + int.from_bytes(f"{t['n']}|{t['dob']}".encode(), 'little') % 900000)
            if pid in have or pid in used:
                continue
            used.add(pid)
            sq.append({'id': pid, 'name': t['n'], 'prim': CH_POS.get(t['pos'], 'CMF'), 'age': age, 'bd': t['dob'], 'nat': TM_NAT.get(t.get('nat'), t.get('nat')), 'no': t.get('no'),
                       'ht': t.get('ht'), 'ft': t.get('ft'), 'eur': t.get('eur'), 'cy': t.get('con'), 'tm': 1, 'w': hit if isw else None})
        return sq
    olg = {fold(k): v for k, v in (other_lg or {}).items()}
    def find(full, short):
        if fold(full) in olg:   # a club of another league the game plays (Ligue 1): its own squad, not a foreign one
            return ('lg', olg[fold(full)])
        for nm in (full, short, EU_ALIAS.get(full)):
            if nm and fold(nm) in lg_name:
                return ('lg', lg_name[fold(nm)])
            if nm and fold(nm) in wc:
                return ('w', wc[fold(nm)])
        return ('x', EU_IDS.get(full))
    lineups = None
    def from_lineups(tid):
        nonlocal lineups
        if lineups is None:
            try:
                base = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'cache')
                lineups = (json.load(open(os.path.join(base, 'lineups.json'), encoding='utf-8')), json.load(open(os.path.join(base, 'fixtures.json'), encoding='utf-8')))
            except (OSError, ValueError):
                lineups = ({}, {})
        lu, fx = lineups; cnt, info = {}, {}
        for fid, f in sorted(fx.items(), key=lambda kv: kv[1].get('d', ''), reverse=True):
            side = (lu.get(fid) or {}).get(str(tid))
            if not side:
                continue
            for x in side.get('xi', []):
                cnt[x[0]] = cnt.get(x[0], 0) + 1; info.setdefault(x[0], x)
        return [{'id': pid, 'name': info[pid][2] if len(info[pid]) > 2 else str(pid), 'prim': _GRID_POS.get(info[pid][3] if len(info[pid]) > 3 else '', 'CMF') if info[pid][1] != '1:1' else 'GK',
                 'mn': cnt[pid] * 90, 'age': None, 'nat': None, 'no': None, 'ovr': None} for pid in sorted(cnt, key=lambda k: -cnt[k])][:23]
    comps, eclubs, eplayers, done = [], [], [], set()
    for key in ('ucl', 'uel', 'uecl'):
        cp = (src.get('comps') or {}).get(key)
        if not cp:
            continue
        ids, nm2id = [], {}
        for full, short in cp['teams']:
            kind, c = find(full, short)
            if kind == 'lg':
                tid = c
            elif kind == 'w':
                tid = c['id']
            elif c:
                tid = c
            else:
                continue
            nm2id[full] = tid; ids.append(tid)
            if kind == 'lg' or tid in done:
                continue
            done.add(tid)
            wcl = c if kind == 'w' else {'id': tid, 'name': EU_SHORT.get(full, short), 'ctry': EU_CTRY.get(tid), 'elo': None}
            q = round(q_of(wcl['elo']) + EU_LEAGUE_ADJ.get(wcl.get('ctry'), -5), 1) if wcl.get('elo') else None
            raw = sorted(by_club.get(tid, []), key=lambda p: -(p.get('mn') or p.get('starts') or 0)) if kind == 'w' else from_lineups(tid)
            if full in TMS and vfit:
                sq = from_tm(full, raw, kind == 'w')
                fv = {p['id']: sum(cf * v for cf, v in zip(vfit[1], vfit[0](p.get('eur') or .1, min(p['age'], 33), p['prim'] == 'GK'))) for p in sq}   # past 33 the fit's age term runs beyond the league's players
                top = statistics.mean(sorted(fv.values(), reverse=True)[:14]) if fv else 0
                rows = [(p, max(-16, fv[p['id']] - top), random.Random(p['id'])) for p in sq]
            else:
                gks = [p for p in raw if p.get('prim') == 'GK'][:3]; out = [p for p in raw if p.get('prim') != 'GK'][:20]
                sq = [p for p in gks + out if p['id'] not in have]
                wv = [p['ovr'] for p in sq if p.get('ovr')]
                top = statistics.mean(sorted(wv, reverse=True)[:14]) if wv else None
                rows = []
                for i, p in enumerate(sq):
                    rr = random.Random(p['id'])
                    rel = (p['ovr'] - top) * .55 if p.get('ovr') and top else -(i * .45) + 2
                    rows.append((p, rel, rr))
            if len(sq) < 14:
                continue
            eclubs.append({'id': tid, 'name': wcl['name'], 'full': full, 'ctry': wcl.get('ctry'), 'kit': kits.get(wcl['name']) or kits.get(alias.get(wcl['name'], '')) or kits.get(full) or ['#3A3F55', '#FFFFFF'],
                           'q': q, 'eu': key, '_rows': rows})
        fx = [[d, nm2id[h], nm2id[a]] for d, h, a in cp.get('fx', []) if h in nm2id and a in nm2id]
        comps.append({'k': key, 'name': cp['name'], 'champion': cp.get('champion'), 'teams': sorted(ids), 'fx': fx, **({'final': src['final'][key]} if (src.get('final') or {}).get(key) else {})})
    # clubs that only play the qualifying rounds and that the game has from nowhere but a Transfermarkt squad page
    # (tm_europe.json qual.add): that squad; their level that of their country's clubs in the draft game (Elo), set by
    # their value against the country's (a club worth half as much a little weaker)
    for ad in ((src.get('qual') or {}).get('add') or []):
        full = ad['full']
        if full not in TMS or not vfit or ad['id'] in done:
            continue
        sq = from_tm(full, [], False)
        if len(sq) < 14:
            continue
        fv = {p['id']: sum(cf * v for cf, v in zip(vfit[1], vfit[0](p.get('eur') or .1, min(p['age'], 33), p['prim'] == 'GK'))) for p in sq}
        top = statistics.mean(sorted(fv.values(), reverse=True)[:14])
        rows = [(p, max(-16, fv[p['id']] - top), random.Random(p['id'])) for p in sq]
        mates = [q_of(c['elo']) + EU_LEAGUE_ADJ.get(c.get('ctry'), -5) for c in world['clubs'] if c.get('ctry') == ad['ctry'] and c.get('elo')]
        q0 = (statistics.mean(mates) if mates else 64.0) + 1.5 * math.log(max(.5, TMS[full].get('value') or 5) / 10)
        done.add(ad['id'])
        eclubs.append({'id': ad['id'], 'name': ad['name'], 'full': full, 'ctry': ad['ctry'], 'kit': kits.get(ad['name']) or kits.get(full) or ['#3A3F55', '#FFFFFF'],
                       'q': round(q0, 1), 'eu': 'q', '_rows': rows, **({'coach': ad['coach']} if ad.get('coach') else {})})
    # strength for a club without an Elo: below the weakest of its cup
    for c in eclubs:
        if c['q'] is None:
            mates = [x['q'] for x in eclubs if x['eu'] == c['eu'] and x['q'] is not None]
            c['q'] = round(min(mates) - 1.5, 1) if mates else 68.0
    # a league whose team values Transfermarkt gives (tm_values.json leagues): its clubs keep the league's level from Elo,
    # spread within it by value (q = league mean + 0.8 x 6.7 x (ln value - mean ln value))
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_values.json'), encoding='utf-8') as f:
            LV = json.load(f).get('leagues') or {}
    except (OSError, ValueError):
        LV = {}
    for ctry, lv in LV.items():
        vals = lv.get('clubs') or {}
        mates = [c for c in eclubs if c.get('ctry') == ctry and vals.get(c.get('full'))]
        if len(mates) >= 3:
            mq = statistics.mean(c['q'] for c in mates); ml = statistics.mean(math.log(vals[c['full']]) for c in mates)
            for c in mates:
                c['q'] = round(mq + .8 * 6.7 * (math.log(vals[c['full']]) - ml), 1)
    for c in eclubs:
        rows = c.pop('_rows'); ovrs = []
        for p, rel, rr in rows:
            prim = p.get('prim') or 'CMF'; gk = prim == 'GK'
            ovr = int(round(max(45, min(93, c['q'] + rel + (rr.random() - .5) * 2))))
            # positions and attributes as for the leagues' players: the draft game's player, else his starts in the line-ups
            w = p.get('w') if p.get('tm') else (p if p.get('lvl') is not None else None)
            pl, sh = api_positions(prim, w, ((lastseen or {}).get(p['id']) or [None, None, {}])[2] if p['id'] > 0 else {})
            ht = p.get('ht') or (w or {}).get('ht')
            # his age from his date of birth when the API's people have it (the squad list's age can be a season old: ter Stegen 33, not 34)
            pe = (people or {}).get(str(p['id'])) if p['id'] > 0 else None
            if pe and pe.get('bd'): p['age'] = age_of(pe, today)
            a, r, style = make_attrs(p['id'], prim, pl, ovr, ht, None, p.get('age') or 26, lambda m: 0.0, random.Random(f"cm-{p['id']}"))
            eur = p.get('eur') or (TM_FACTS.get(str(p['id'])) or {}).get('eur')   # a value a Transfermarkt page gave
            val = (round(eur / 1.17, 1) if eur >= 1.17 else round(max(.05, eur / 1.17), 2)) if eur else round(max(.3, 2 ** ((ovr - 70) / 4)), 1)
            eplayers.append({'id': p['id'], 'n': p['name'], 'nat': p.get('nat'), 'age': p.get('age') or 26, 'no': p.get('no'), 'club': c['id'], 'prim': prim,
                             'pos': pl, 'ovr': ovr, 'r': r, 'a': a, 'style': style, 'val': val, 'eu': 1, **({'pc': sh} if sh else {}),
                             **{k: p[k] for k in ('bd', 'ht', 'ft', 'cy') if p.get(k)}})
            ovrs.append(ovr)
        c['q'] = round(statistics.mean(sorted(ovrs, reverse=True)[:14]), 1)
    # the qualifying phase as it really began (Wikipedia's entry lists of the three cups): the game replays it from there
    q = src.get('qual') or {}
    qual = {'entrants': [{k: e[k] for k in ('k', 'r', 'p', 'id')} for e in q.get('entrants') or []], 'lpb': q.get('lpb') or {}} if q.get('entrants') else None
    return {'season': src.get('season'), 'comps': comps, 'clubs': eclubs, 'players': eplayers, **({'qual': qual} if qual else {})}


# ---- the Club World Cup (every four years) and the UEFA Super Cup's honours (pipeline/tm_cwc.json) ----
# the clubs from outside Europe: their strength comes from Transfermarkt's team values (_value_scale); these old
# estimates stand in only for a club missing there
CWC_Q = {'Al-Ahli SFC': 75, 'Auckland FC': 66, 'Sociedade Esportiva Palmeiras': 77, 'CR Flamengo': 78, 'Botafogo de Futebol e Regatas': 75, 'Fluminense Football Club': 74,
         'CA River Plate': 76, 'CA Boca Juniors': 75, 'CF Monterrey': 74, 'CF Pachuca': 71, 'Inter Miami CF': 72, 'Seattle Sounders FC': 70,
         'Los Angeles FC': 71, 'Al Ahly FC': 72, 'Esperance Tunis': 69, 'Mamelodi Sundowns FC': 71, 'Wydad Casablanca': 68,
         'Al-Hilal SFC': 77, 'Al-Ain FC': 70, 'Urawa Red Diamonds': 70, 'Ulsan HD FC': 69, 'Auckland City FC': 60}
CWC_KIT = {'Deportivo Toluca': ['#D0021B', '#FFFFFF'], 'CD Cruz Azul': ['#0047AB', '#FFFFFF'], 'Pyramids FC': ['#0B1F4B', '#7EC8E3'], 'Al-Ahli SFC': ['#0A8F3C', '#FFFFFF'], 'Auckland FC': ['#0B1F3A', '#3DB7E4'], 'Sociedade Esportiva Palmeiras': ['#006437', '#FFFFFF'], 'CR Flamengo': ['#C8102E', '#000000'], 'Botafogo de Futebol e Regatas': ['#000000', '#FFFFFF'],
           'Fluminense Football Club': ['#7A1A2E', '#00613C'], 'CA River Plate': ['#FFFFFF', '#E30613'], 'CA Boca Juniors': ['#103F79', '#F3B229'],
           'CF Monterrey': ['#0B2341', '#FFFFFF'], 'CF Pachuca': ['#004B87', '#FFFFFF'], 'Inter Miami CF': ['#F7B5CD', '#231F20'],
           'Seattle Sounders FC': ['#5D9741', '#005595'], 'Los Angeles FC': ['#000000', '#C39E6D'], 'Al Ahly FC': ['#C8102E', '#FFFFFF'],
           'Esperance Tunis': ['#C8102E', '#F5C400'], 'Mamelodi Sundowns FC': ['#F5D000', '#00843D'], 'Wydad Casablanca': ['#D50000', '#FFFFFF'],
           'Al-Hilal SFC': ['#1A3E8C', '#FFFFFF'], 'Al-Ain FC': ['#5B2A86', '#FFFFFF'], 'Urawa Red Diamonds': ['#E60012', '#FFFFFF'],
           'Ulsan HD FC': ['#0A3D91', '#F5C400'], 'Auckland City FC': ['#0D2B6B', '#FFFFFF']}
_SQ_POS = {'Goalkeeper': 'GK', 'Defender': 'CB', 'Midfielder': 'CMF', 'Attacker': 'CF'}


def _value_scale(clubs):
    """Strength from Transfermarkt's team values (pipeline/tm_values.json): q = a + b * ln(value of the best 18), fitted
    on the league's own clubs in the list. Returns (q_of(tm_name, conf) or None, the values)."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_values.json'), encoding='utf-8') as f:
            tv = json.load(f)
    except (OSError, ValueError):
        return None
    V = tv.get('clubs') or {}
    lg = {re.sub(r'[^a-z0-9]', '', _fold(c.get('name') or '')): c['q'] for c in clubs if c.get('q')}
    pts = []
    for nm, v in V.items():
        if v.get('conf') != 'UEFA' or 'Premier League' not in (v.get('comp') or ''):
            continue
        k = re.sub(r'[^a-z0-9]', '', _fold(re.sub(r' (FC|AFC)$|^AFC ', '', nm)))
        hit = next((q for kk, q in lg.items() if kk and (kk == k or kk in k or k in kk)), None)
        if hit:
            pts.append((math.log(v['top18']), hit))
    if len(pts) < 6:
        return None
    mx = statistics.mean(x for x, _ in pts); my = statistics.mean(y for _, y in pts)
    b = sum((x - mx) * (y - my) for x, y in pts) / max(1e-9, sum((x - mx) ** 2 for x, _ in pts)); a = my - b * mx
    bonus = tv.get('world_bonus', 10)
    floor = {}
    for v in V.values():
        floor[v['conf']] = min(floor.get(v['conf'], 1e9), v['top18'])
    conf_key = {'Concacaf': 'CONCACAF'}
    def q_of(name, conf):
        c = conf_key.get(conf, conf)
        v = (V.get(name) or {}).get('top18') or (floor.get(c, 0) * .8 or None)
        if not v:
            return None
        return round(a + b * math.log(v) + (bonus if c != 'UEFA' else 0), 1)
    return q_of


def build_cwc(out_players, today, clubs_lg=None, people=None):
    """The Club World Cup's shape (groups, dates, bracket) from its 2025 edition, its clubs from outside Europe with
    their squads (fetched by update.py into data/cache/cwc.json), and the honours (2025 winners, the 2026 Super Cup)."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tm_cwc.json'), encoding='utf-8') as f:
            src = json.load(f)
    except (OSError, ValueError):
        return None
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'cache', 'cwc.json'), encoding='utf-8') as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    by_pos = {}
    for x in out_players:
        if x.get('a') and x.get('r'):
            by_pos.setdefault(x['prim'], []).append(x)
    have = {x['id'] for x in out_players}
    vq = _value_scale(clubs_lg or [])
    groups = src['groups']; slot = {t: (g, i) for g, L in groups.items() for i, t in enumerate(L)}
    gfx = [[d, g, slot[h][1], slot[a][1]] for d, g, h, a in src['fx']]
    clubs, players = [], []
    for r in src.get('rest', []):
        e = cache.get(r['tm']) or {}
        if not e.get('id') or not e.get('p'):
            continue
        q0 = (vq and vq(r['tm'], r['conf'])) or CWC_Q.get(r['tm'], 70)   # Transfermarkt's team value; our old estimate only if it is missing
        raw = [p for p in e['p'] if p[0] not in have]
        det, where = e.get('d') or {}, e.get('pos') or {}
        starts = lambda p: sum((where.get(str(p[0])) or {}).values())
        # the 23: those who started most in the last ten matches first, with at least 6 defenders, 6 midfielders and
        # 4 forwards (the squad list runs keepers, defenders, midfielders, forwards: its first 20 were mostly defenders)
        gks = sorted([p for p in raw if p[4] == 'Goalkeeper'], key=lambda p: -starts(p))[:3]
        out = sorted([p for p in raw if p[4] != 'Goalkeeper'], key=lambda p: -starts(p)); rest = []
        for grp, n in (('Defender', 6), ('Midfielder', 6), ('Attacker', 4)):
            rest += [p for p in out if p[4] == grp and p not in rest][:n]
        rest += [p for p in out if p not in rest][:max(0, 20 - len(rest))]
        sq = gks + rest
        if len(sq) < 14:
            continue
        rows = []
        for p in sq:
            rr = random.Random(p[0]); age = p[2] if p[2] and 15 <= p[2] <= 45 else 26   # the API now and then gives a year for an age (Tawfik Mohamed: 2025)
            rel = (rr.random() - .5) * 6 + min(4, starts(p) * .5) + (1.5 if 24 <= age <= 30 else -1 if age < 21 or age > 33 else 0)   # regulars stronger
            rows.append((p, rel, rr))
        top = statistics.mean(sorted((x[1] for x in rows), reverse=True)[:14])
        ovrs = []
        for p, rel, rr in rows:
            w = where.get(str(p[0])) or {}; d = det.get(str(p[0])) or [None, None, None, None]
            prim = max(w, key=w.get) if w and p[4] != 'Goalkeeper' else _SQ_POS.get(p[4], 'CMF'); gk = prim == 'GK'
            also = [k for k, n in sorted(w.items(), key=lambda kv: -kv[1]) if k != prim and n >= 2 and k != 'GK'][:2]
            ovr = int(round(max(45, min(90, q0 + rel - top))))
            pool = by_pos.get(prim) or by_pos.get('CMF')
            pool = [x for x in pool if x.get('ht')] or pool   # a player added by hand without a height is no template
            tpl = min(pool, key=lambda x: (abs(x['ovr'] - ovr), x['id'])); drop = tpl['ovr'] - ovr
            a = {kk: max(40, min(99, int(round(v - drop * (1 if (kk in GK_KEYS) == gk else .6) + (rr.random() - .5) * 6)))) for kk, v in tpl['a'].items()}
            rp = {kk: max(30, min(99, v - drop)) for kk, v in tpl['r'].items()}; rp[prim] = ovr
            if not d[1] and (people or {}).get(str(p[0]), {}).get('bd'): d = [d[0], people[str(p[0])]['bd'][:10], d[2], d[3]]   # the date of birth from the API's people when the club page lacks it
            age = age_of({'bd': d[1]}, today) if d[1] else (p[2] if p[2] and 15 <= p[2] <= 45 else 26)
            # the squad list's name ('Alex Sandro'); for an initial, the first name from the player pages ('E. Pulgar' -> 'Erick Pulgar')
            nm = (d[3].split(' ')[0] + ' ' + re.sub(r'^\w\.\s*', '', p[1])) if d[3] and re.match(r'^\w\.', p[1] or '') else (p[1] or d[3])
            players.append({'id': p[0], 'n': nm, 'nat': d[0], 'age': age, **({'bd': d[1]} if d[1] else {}), **({'ht': d[2]} if d[2] else {}), 'no': p[3], 'club': e['id'], 'prim': prim, 'pos': [prim] + also, 'ovr': ovr,
                            'r': rp, 'a': a, 'style': tpl.get('style'), 'val': round(max(.3, 2 ** ((ovr - 70) / 4)), 1), 'eu': 1})
            ovrs.append(ovr)
        clubs.append({'id': e['id'], 'name': r['short'], 'full': r['tm'], 'ctry': r['country'], 'conf': r['conf'], 'kit': CWC_KIT.get(r['tm'], ['#3A3F55', '#FFFFFF']),
                      'q': round(statistics.mean(sorted(ovrs, reverse=True)[:14]), 1), **({'ic': 1} if r.get('ic_only') else {'cwc': 1})})
    return {'edition': src.get('edition', 2025), 'gfx': gfx, 'ko': src['ko'], 'slots': src.get('slots'), 'winner': src.get('winner'), 'runner_up': src.get('runner_up'),
            'super_cup': src.get('super_cup') or {}, 'ic': src.get('intercontinental') or {}, 'qualified': src.get('qualified') or {}, 'clubs': clubs, 'players': players}
