"""Staff Summary (GV Summary that waits while run_utci is off): spatial/temporal averages of the LB UTCI Comfort output.
Inputs:  utci (list of hourly collections, one per receptor), fract (list), svf (list)
Outputs: result (text), utci_day_mean, utci_14_mean, svf_mean, sun_frac_day, point_day_mean (list, for colouring)
"""
if not (utci and utci[0] is not None):
    result = 'no UTCI yet: set run_utci = True (about 3 min per run)'
else:
    vals = [list(c.values) for c in utci]
    n_h = len(vals[0])
    i14 = [d.hour for d in utci[0].datetimes].index(14)
    point_day_mean = [sum(v) / n_h for v in vals]
    utci_day_mean = sum(point_day_mean) / len(vals)
    utci_14_mean = sum(v[i14] for v in vals) / len(vals)
    svf_mean = sum(svf) / len(svf)
    sun_frac_day = sum(sum(c.values) / len(c) for c in fract) / len(fract)
    result = "daytime UTCI %.2f C | 14:00 UTCI %.2f C | very strong heat stress (>= 38 C) at 14:00: %.0f %% of points | sky view %.2f | in sun %.0f %% | %d points" % (
        utci_day_mean, utci_14_mean, 100.0 * sum(1 for v in vals if v[i14] >= 38) / len(vals), svf_mean, 100 * sun_frac_day, len(vals))
    print("UTCI day %.3f | 14h %.3f | svf %.4f | sun %.4f | %d pts" % (utci_day_mean, utci_14_mean, svf_mean, sun_frac_day, len(vals)))
