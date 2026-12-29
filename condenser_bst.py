"""
NH3 recovery condenser train for the Li metal + liquid NH3 route.
Equipment sizing, purchase cost and energy with BioSTEAM.

Flowsheet basis ("Ishas flow sheet calcs.xlsx", sheet "Condenser simulation"):
  S8   NH3 vapour from the glove box, 307 kg/h at 25 C and 1 atm, 8 h batch
  E-101  desuperheat and condense to saturated liquid (-33.3 C), propylene refrigerant (-45.6 C)
  E-102  subcool the liquid to -70 C; the flowsheet uses a dry-ice bath (-76 C),
         BioSTEAM sizes it with its own refrigerant (ethylene) and the dry ice is computed from the duty
  S10  subcooled liquid NH3 to storage

Stream numbers S8 to S10 match the figure and stream table in the workbook
(sheet "Our method_sol state", section 14a).

Costs are in 2022 US$ at CEPCI 816. The workbook equipment cost ($49,645) comes from the
separate condenser design sheet (U = 0.6 and 0.25 kW/m2/K), not from this BioSTEAM sizing.

Run:  python condenser_bst.py
Requires: biosteam 2.54 (pip install biosteam==2.54)
"""
import warnings
import biosteam as bst

warnings.filterwarnings('ignore')

# ---------------------------------------------------------------- inputs
CEPCI = 816
NH3_FLOW = 307.0             # kg/h NH3 vapour
T_IN = 298.15                # K
T_SUBCOOL = 203.15           # K (-70 C)
BATCH_H = 8.0                # h per batch, one batch per day
DRY_ICE_DH = 571.0           # kJ/kg, CO2 sublimation heat
LFP_PER_DAY = 14064.4873787526   # kg/day pretreated LFP (sheet "Pretreatment")

bst.settings.set_thermo(['NH3'])
bst.settings.CEPCI = CEPCI

# ---------------------------------------------------------------- streams and units
S8 = bst.Stream('S8_NH3_vapour', NH3=NH3_FLOW, T=T_IN, P=101325, phase='g', units='kg/hr')
E101 = bst.HXutility('E101', ins=S8, outs='S9_NH3_saturated_liquid', V=0, rigorous=True)
E102 = bst.HXutility('E102', ins=E101-0, outs='S10_NH3_subcooled', T=T_SUBCOOL, rigorous=False)
sys = bst.System('NH3_condensation', path=[E101, E102])
sys.simulate()

# ---------------------------------------------------------------- report
def line(c='-'): print(c * 78)

if __name__ == '__main__':
    line('=')
    print(f'NH3 CONDENSER TRAIN   BioSTEAM {bst.__version__}, CEPCI {CEPCI}')
    line('=')

    print('\n1. Stream table')
    line()
    print(f'{"Stream":26s}{"kg/h":>9s}{"T (C)":>9s}{"P (kPa)":>9s}  phase')
    for s in [S8, E101.outs[0], E102.outs[0]]:
        print(f'{s.ID:26s}{s.F_mass:9.1f}{s.T - 273.15:9.2f}{s.P / 1000:9.2f}  {s.phase}')

    print('\n2. Equipment design')
    line()
    for u, name in ((E101, 'E-101 condenser'), (E102, 'E-102 subcooler')):
        d = u.design_results; hu = u.heat_utilities[0]
        print(f'{name}: duty {-u.Hnet:,.0f} kJ/h ({-u.Hnet / 3600:.1f} kW), area {d["Area"]:.1f} ft2, '
              f'U {d["Overall heat transfer coefficient"]:.2f} kW/m2/K, LMTD {d["Log-mean temperature difference"]:.1f} K')
        print(f'    refrigerant {hu.agent.ID} at {hu.agent.T - 273.15:.1f} C, {hu.flow:.2f} kmol/h')

    print('\n3. Equipment cost (2022 US$, CEPCI 816)')
    line()
    print(f'{"Unit":30s}{"baseline $":>12s}{"purchase $":>12s}{"installed $":>13s}')
    for u in sys.units:
        base = sum(u.baseline_purchase_costs.values())
        print(f'{u.ID:30s}{base:12,.0f}{u.purchase_cost:12,.0f}{u.installed_cost:13,.0f}')
    tot_p = sum(u.purchase_cost for u in sys.units)
    tot_i = sum(u.installed_cost for u in sys.units)
    line()
    print(f'{"CONDENSER TRAIN TOTAL":30s}{"":12s}{tot_p:12,.0f}{tot_i:13,.0f}')
    print('Purchase = baseline double-pipe cost x material and pressure factors.')

    print('\n4. Energy (heat removed; refrigeration electricity = heat / COP of the chiller)')
    line()
    q101 = -E101.Hnet * BATCH_H / 3600; q102 = -E102.Hnet * BATCH_H / 3600
    print(f'E-101 heat removed per batch   {q101:9,.1f} kWh')
    print(f'E-102 heat removed per batch   {q102:9,.1f} kWh')
    print(f'Total heat removed per batch   {q101 + q102:9,.1f} kWh = {(q101 + q102) / LFP_PER_DAY:.4f} kWh/kg LFP')
    print(f'Dry ice for E-102 per batch    {-E102.Hnet * BATCH_H / DRY_ICE_DH:9,.0f} kg')
    print(f'Liquid NH3 per batch           {E102.outs[0].F_mass * BATCH_H:9,.1f} kg = '
          f'{E102.outs[0].F_vol * 1000 * BATCH_H:,.0f} L at -70 C')
    for u in sys.units:
        hu = u.heat_utilities[0]
        print(f'{u.ID} refrigerant utility cost (BioSTEAM default prices): ${hu.cost:.2f}/h')

    print('\n5. Values used in the workbook (sheet "Our method_sol state")')
    line()
    print(f'Section 5, condenser purchase cost:   $49,645 (condenser design sheet); this script ${tot_p:,.0f}')
    print(f'Section 6, NH3 condenser train:       1,126 kWh/day (one batch per day); this script {q101 + q102:,.1f} kWh')
