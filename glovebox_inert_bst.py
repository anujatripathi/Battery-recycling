"""
Glove box (relithiation reactor under an inert argon atmosphere, 1 atm) for the
Li metal + liquid NH3 route. Equipment sizing, purchase cost and energy with BioSTEAM.

Same as glovebox_bst.py except that R1 runs at atmospheric pressure under an argon
blanket instead of a 10 kPa vacuum: no liquid-ring vacuum pump; an argon sweep purges
the headspace and leaves with the NH3 vapour to the condenser train, where it is vented.
Argon rather than nitrogen, because lithium metal reacts with N2 at room temperature (Li3N).

Flowsheet basis ("Ishas flow sheet calcs.xlsx", sheet "Glove box"):
  SF1  screw feeder   spent LFP, 586 kg/h (14,064 kg/day / 24 h)
  P1   pump           liquid NH3 from storage, 467 kg/h at -33 C
  R1   jacketed CSTR  0.60 m3, 1 min mixing, 1 atm under argon (no vacuum pump)
  Li metal charged to R1: 85 kg/day
  Outlets: relithiated LFP (to dryer and tube furnace), NH3 vapour (to the condenser train)

Stream numbers S1 to S7 match the figure and stream table in the workbook
(sheet "Our method_sol state", section 14a).

Costs are in 2022 US$ at CEPCI 816, as in the workbook (section 5, glove box).

Run:  python glovebox_bst.py
Requires: biosteam 2.54 (pip install biosteam==2.54)
"""
import warnings
import biosteam as bst
import thermosteam as tmo

warnings.filterwarnings('ignore')        # BioSTEAM warns that R1 is below its vessel cost-correlation range

# ---------------------------------------------------------------- inputs
CEPCI = 816                  # cost index used for all BioSTEAM equipment in the workbook
FEED_LFP = 586.0             # kg/h spent LFP
LFP_SPLIT = (0.935, 0.065)   # mass fraction LiFePO4 / FePO4 in spent LFP
NH3_FLOW = 467.0             # kg/h liquid NH3
LI_FLOW = 85.0 / 24          # kg/h Li metal
T_NH3 = 239.8                # K, liquid NH3 at its normal boiling point (-33.35 C)
V_R1 = 0.60                  # m3, reactor volume from the flowsheet
TAU = 1 / 60                 # h, 1 min mixing
P_R1 = 101325.               # Pa, atmospheric, inert argon blanket
AR_CHANGES_PER_H = 10        # headspace volume changes per hour (purge + sweep), assumption
AR_PRICE = 1.50              # $/kg bulk liquid argon delivered, assumption
RHO_AR = 1.784               # kg/m3 argon at 0 C, 1 atm
AGITATOR_KW = 2.1            # kW for the 0.60 m3 reactor (flowsheet)
HOURS_PER_DAY = 8            # glove box runs during the 8 h NH3 batch
LFP_PER_DAY = 14064.4873787526   # kg/day pretreated LFP (sheet "Pretreatment")

# ---------------------------------------------------------------- chemicals
NH3 = tmo.Chemical('NH3')
Ar = tmo.Chemical('Ar')

def solid(ID, MW, rho):
    """User-defined solid: molar mass (g/mol) and density (kg/m3)."""
    c = tmo.Chemical(ID, search_db=False, phase='s', MW=MW, default=True)
    c.V.add_model(MW / rho / 1e6)        # molar volume, m3/mol
    c.Cn.add_model(0.9 * MW)             # approximate solid heat capacity, J/mol/K
    return c

LFP = solid('LiFePO4', 157.76, 3600)
FP = solid('FePO4', 150.82, 2870)
Li = solid('Li', 6.94, 534)
bst.settings.set_thermo(tmo.Chemicals([NH3, Ar, LFP, FP, Li]))
bst.settings.CEPCI = CEPCI

# ---------------------------------------------------------------- streams
S1 = bst.Stream('S1_spent_LFP', LiFePO4=FEED_LFP * LFP_SPLIT[0], FePO4=FEED_LFP * LFP_SPLIT[1], units='kg/hr')
S3 = bst.Stream('S3_liquid_NH3', NH3=NH3_FLOW, phase='l', T=T_NH3, units='kg/hr')
S5 = bst.Stream('S5_Li_metal', Li=LI_FLOW, units='kg/hr')
AR_FLOW = AR_CHANGES_PER_H * V_R1 * RHO_AR                          # kg/h argon sweep
S11 = bst.Stream('S11_argon', Ar=AR_FLOW, phase='g', units='kg/hr', price=AR_PRICE)

# ---------------------------------------------------------------- units
class RelithiationCSTR(bst.ContinuousStirredTankReactor):
    """Jacketed CSTR at 1 atm under an argon blanket. Li dissolves in liquid NH3,
    relithiates the LFP, and the NH3 evaporates and leaves with the argon sweep."""
    _N_ins = 4
    _N_outs = 2
    tau_basis = 'ins'
    tau_phases = ('l', 's')
    default_heat_exchanger_configuration = 'jacketed'

    def _design(self):
        P = self.P
        self.P = 101325.                 # size the vessel wall at atmospheric rating
        super()._design()
        self.P = P
        D = self.design_results
        D['Total volume'] = D['Reactor volume'] * D['Number of reactors']
        # no vacuum system: the vessel operates at atmospheric pressure under argon

    def _run(self):
        lfp, liq_nh3, li, argon = self.ins
        product, vapour = self.outs
        product.mix_from([lfp, li]); product.phase = 's'
        vapour.mix_from([liq_nh3, argon]); vapour.phase = 'g'; vapour.T = self.T; vapour.P = self.P

SF1 = bst.ScrewFeeder('SF1', ins=S1, outs='S2_spent_LFP')
P1 = bst.Pump('P1', ins=S3, outs='S4_liquid_NH3')
R1 = RelithiationCSTR('R1', ins=(SF1-0, P1-0, S5, S11), outs=('S6_relithiated_LFP', 'S7_NH3_vapour'),
                      tau=TAU, P=P_R1, V_wf=0.8, T=T_NH3, adiabatic=True,
                      kW_per_m3=AGITATOR_KW / V_R1)

sys = bst.System('glovebox', path=[SF1, P1, R1])
sys.simulate()
# set the working fraction so the reactor volume equals the flowsheet value (0.60 m3)
F_vol = sum(s.F_vol for s in R1.ins if s.phase in R1.tau_phases)      # m3/h
R1.V_wf = F_vol * R1.tau / V_R1
sys.simulate()

# ---------------------------------------------------------------- report
def line(c='-'): print(c * 78)

if __name__ == '__main__':
    line('=')
    print(f'GLOVE BOX (relithiation reactor, 1 atm argon)   BioSTEAM {bst.__version__}, CEPCI {CEPCI}')
    line('=')

    print('\n1. Stream table')
    line()
    print(f'{"Stream":24s}{"kg/h":>10s}{"T (C)":>9s}{"P (kPa)":>9s}  {"phase":7s} composition (kg/h)')
    for s in [S1, SF1.outs[0], S3, P1.outs[0], S5, S11, *R1.outs]:
        comp = ', '.join(f'{c.ID} {m:,.2f}' for c, m in zip(s.chemicals, s.mass) if m > 1e-9)
        print(f'{s.ID:24s}{s.F_mass:10.2f}{s.T - 273.15:9.2f}{s.P / 1000:9.2f}  {s.phase:7s} {comp}')

    print('\n2. Equipment design')
    line()
    d = P1.design_results
    print(f'P1  centrifugal pump: {d["Flow rate"]:.2f} gpm, head {d["Head"]:.1f} ft, '
          f'efficiency {d["Efficiency"]:.0%}, motor {d["Motor size"]:.2f} hp')
    d = R1.design_results
    print(f'R1  jacketed CSTR: volume {d["Reactor volume"]:.2f} m3, residence time {d["Residence time"] * 60:.1f} min, '
          f'P {P_R1 / 1000:.0f} kPa (argon blanket)')
    print(f'    vessel: D {d["Diameter"]:.2f} ft, L {d["Length"]:.2f} ft, wall {d["Wall thickness"]:.2f} in, '
          f'weight {d["Weight"]:,.0f} lb')

    print('\n3. Equipment cost (2022 US$, CEPCI 816)')
    line()
    print(f'{"Unit / item":52s}{"purchase $":>12s}{"installed $":>13s}')
    for u in sys.units:
        for item, cost in u.purchase_costs.items():
            print(f'  {u.ID} {item:47s}{cost:12,.0f}')
        print(f'{u.ID + " total":52s}{u.purchase_cost:12,.0f}{u.installed_cost:13,.0f}')
    tot_p = sum(u.purchase_cost for u in sys.units)
    tot_i = sum(u.installed_cost for u in sys.units)
    line()
    print(f'{"GLOVE BOX TOTAL (SF1 + P1 + R1)":52s}{tot_p:12,.0f}{tot_i:13,.0f}')
    v = R1.baseline_purchase_costs['Vertical pressure vessel']
    print(f'Note: R1 vessel ${v:,.0f} baseline x material factor '
          f'{R1.purchase_costs["Vertical pressure vessel"] / v:.1f} (stainless steel).')

    print('\n4. Energy')
    line()
    for u in sys.units:
        print(f'{u.ID:4s} electricity {u.power_utility.rate:8.2f} kW')
    kw = sum(u.power_utility.rate for u in sys.units)
    kwh_day = kw * HOURS_PER_DAY
    print(f'Total electricity           {kw:8.2f} kW  (R1 = agitator only, no vacuum pump)')
    print(f'Operating time              {HOURS_PER_DAY:8d} h/day (8 h NH3 batch)')
    print(f'Glove-box electricity       {kwh_day:8,.1f} kWh/day = {kwh_day / LFP_PER_DAY:.4f} kWh/kg LFP')
    ar_day = AR_FLOW * HOURS_PER_DAY
    print(f'Argon sweep                 {AR_FLOW:8.2f} kg/h = {ar_day:,.1f} kg/day = ${ar_day * AR_PRICE:,.0f}/day '
          f'= ${ar_day * AR_PRICE / LFP_PER_DAY:.5f}/kg LFP ({AR_CHANGES_PER_H} headspace changes/h, ${AR_PRICE}/kg)')
    print(f'Heat to evaporate NH3 in R1 {R1.Hnet:8,.0f} kJ/h = {R1.Hnet / 3600:.1f} kW '
          '(adiabatic in the model; supplied by ambient, no utility assigned)')

    print('\n5. Values used in the workbook (sheet "Our method_sol state")')
    line()
    print(f'Section 5, glove box purchase cost:   vacuum case $297,316 (flowsheet run); inert case ${297316 - 235572:,} '
          f'(flowsheet value minus the $235,572 liquid-ring vacuum system); this script ${tot_p:,.0f}')
    print('Note: BioSTEAM scales agitator power with liquid volume (about 0.04 kW here); the flowsheet value of 2.1 kW is used in the workbook.')
    print(f'Section 6, glove box power:           {kw:.2f} kW x {HOURS_PER_DAY} h = {kwh_day:,.1f} kWh/day')
