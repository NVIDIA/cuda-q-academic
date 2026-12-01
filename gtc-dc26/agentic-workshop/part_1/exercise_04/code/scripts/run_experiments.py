"""Exercise orchestration and exports; learners inspect exercise_4a.py/4b.py."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from model_support import provenance, read_model, save_json, positive

HERE = Path(__file__).resolve().parent
T1_VALUES = [5, 10, 20, 40, 60, 120]
COUPLINGS = [.5, 1, 2, 3, 4, 6, 8]
ACTIVITIES = ["lifetime-comparison", "coupling-comparison", "device-comparison", "t1-sweep", "coupling-sweep"]


def invoke(script, arguments, log):
    command = [sys.executable, str(HERE/script), *map(str,arguments)]
    with log.open("w") as f:
        completed = subprocess.run(command, stdout=f, stderr=subprocess.STDOUT, timeout=210)
    if completed.returncode:
        raise RuntimeError(f"{script} failed; see {log}\n{log.read_text()[-2000:]}")


def csv_file(path, rows):
    if not rows: return
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def fidelity_table(models):
    labels = [f"Coupling={m['device']['coupling']:g}, T1={m['device']['t1_us']:g} µs" for m in models]
    compare = len(models) == 2
    if compare:
        labels.append("Change (second − first, pp)")
    lines = []
    if compare:
        first, second = [model["device"] for model in models]
        if first["coupling"] == second["coupling"]:
            lines.append(f"Lifetime comparison. T₁ increases from {first['t1_us']:g} to "
                         f"{second['t1_us']:g} µs with coupling fixed at {first['coupling']:g}.")
        elif first["t1_us"] == second["t1_us"]:
            lines.append(f"Coupling comparison. Coupling changes from {first['coupling']:g} to "
                         f"{second['coupling']:g} with T₁ fixed at {first['t1_us']:g} µs.")
        lines.extend(["Each row compares the same gate’s average fidelity across the two settings. "
                      "100% is ideal. The last column subtracts the first setting from the second "
                      "in percentage points (pp). A positive change means higher fidelity.", ""])
    lines.extend(["| Gate | " + " | ".join(labels) + " |", "|---|" + "---:|"*len(labels)])
    for gate in ("H", "X", "CX"):
        fidelities = [100*m['gates'][gate]['average_gate_fidelity'] for m in models]
        cells = [f"{value:.6f}%" for value in fidelities]
        if compare:
            cells.append(f"{fidelities[1] - fidelities[0]:+.6f}")
        lines.append("| " + ("CNOT" if gate == "CX" else gate) + " | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def export(folder, activity, models, applications):
    gates=[]; paulis=[]; all_counts=[]; outcomes=[]
    for i,model in enumerate(models):
        base=dict(case=i+1, coupling=model['device']['coupling'], t1_us=model['device']['t1_us'])
        for gate,entry in model['gates'].items():
            gates.append(dict(**base,gate=gate,average_gate_fidelity=entry['average_gate_fidelity'],duration_us=entry['duration_us']))
            for label,p in entry['pauli_probabilities'].items():paulis.append(dict(**base,gate=gate,error=label,probability=p))
    for i,a in enumerate(applications):
        base=dict(case=i+1,coupling=a['device']['coupling'],t1_us=a['device']['t1_us'])
        outcomes.append(dict(**base,shots=a['shots'],successes=a['successes'],success_probability=a['success_probability'],
                             ci95_low=a['wilson95'][0],ci95_high=a['wilson95'][1],seed=a['seed'],target=a['target']))
        for bits,count in a['counts'].items():all_counts.append(dict(**base,bitstring=bits,count=count))
    for name,rows in [('gate_fidelities',gates),('pauli_probabilities',paulis),('algorithm_results',outcomes),('measurement_counts',all_counts)]:
        csv_file(folder/f'{name}.csv', rows)
    summary = fidelity_table(models) if not applications else (
        '| Coupling | T1 (us) | Maximum-cut success | 95% interval |\n|---:|---:|---:|---:|\n' + '\n'.join(
            f"| {a['coupling']:g} | {a['t1_us']:g} | {100*a['success_probability']:.4f}% | [{100*a['ci95_low']:.4f}%, {100*a['ci95_high']:.4f}%] |" for a in outcomes))
    (folder/'summary.txt').write_text(summary+'\n')
    print(summary,flush=True)
    save_json(folder/'results.json',dict(status='complete',activity=activity,models=models,applications=applications))
    render_plot(folder, activity, outcomes)
    print(f"Data: {folder}",flush=True)


def render_plot(folder, activity, outcomes):
    if outcomes:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        axis='t1_us' if activity=='t1-sweep' else 'coupling'
        x=[a[axis] for a in outcomes]; y=[100*a['success_probability'] for a in outcomes]
        err=[[v-100*a['ci95_low'] for v,a in zip(y,outcomes)], [100*a['ci95_high']-v for v,a in zip(y,outcomes)]]
        fig,ax=plt.subplots(figsize=(7.5,4.5),layout='constrained')
        ax.errorbar(x,y,yerr=err,fmt='o-',color='#28775c',capsize=4)
        ax.set(xlabel='T₁ (µs)' if axis=='t1_us' else 'Coupling',ylabel='Maximum-cut success (%)',title='8-qubit max-cut circuit')
        ax.grid(alpha=.2); ax.spines[['top','right']].set_visible(False)
        ax.annotate('1,000,000 shots per setting' if outcomes[0]['shots']==1000000 else f"{outcomes[0]['shots']:,} shots per setting",
                    xy=(.98,.03),xycoords='axes fraction',ha='right',fontsize=9)
        for extension in ('png','svg','pdf'):fig.savefig(folder/f'success.{extension}',dpi=180)
        plt.close(fig)
        print(f"Plot: {folder/'success.png'}",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('activity',choices=ACTIVITIES+['render'])
    p.add_argument('--output',type=Path)
    p.add_argument('--noise-models',type=Path,nargs='+')
    p.add_argument('--shots',type=positive,default=1000000)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--target',choices=['nvidia','density-matrix-cpu'],default='nvidia')
    args=p.parse_args()
    if args.activity=='render':
        if not args.output: p.error('render requires --output pointing to the existing activity folder')
        folder=args.output.resolve()
        data=json.loads((folder/'results.json').read_text())
        if data.get('status')!='complete':p.error('scientific results are incomplete')
        outcomes=[dict(coupling=a['device']['coupling'],t1_us=a['device']['t1_us'],
                       success_probability=a['success_probability'],ci95_low=a['wilson95'][0],
                       ci95_high=a['wilson95'][1],shots=a['shots']) for a in data['applications']]
        render_plot(folder,data['activity'],outcomes)
        manifest=json.loads((folder/'manifest.json').read_text())
        manifest.update(status='complete',reporting_recovered=True)
        manifest.pop('error',None)
        (folder/'manifest.json').write_text(json.dumps(manifest,indent=2))
        return
    if args.activity=='device-comparison' and (not args.noise_models or len(args.noise_models)!=2):
        p.error('device-comparison requires the two --noise-models saved in 4A')
    if args.noise_models and args.activity!='device-comparison':p.error('--noise-models is only for device-comparison')
    folder=(args.output or Path('output')/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+args.activity)).resolve()
    folder.mkdir(parents=True,exist_ok=False)
    manifest=dict(status='running',activity=args.activity,provenance=provenance())
    save_json(folder/'manifest.json',manifest)
    started=time.perf_counter(); models=[];applications=[]
    try:
        cases={'lifetime-comparison':[(1,30),(1,60)],'coupling-comparison':[(.5,60),(2.5,60)],
               't1-sweep':[(1,t) for t in T1_VALUES], 'coupling-sweep':[(c,60) for c in COUPLINGS]}
        if args.activity=='device-comparison':
            paths=args.noise_models
            loaded=[read_model(path) for path in paths]
            if [m['device']['coupling'] for m in loaded]!=[.5,2.5] or any(m['device']['t1_us']!=60 for m in loaded):
                raise ValueError('Use the saved coupling-0.5 and coupling-2.5 models from 4A, in that order')
        else:
            paths=[]
            for i,(c,t1) in enumerate(cases[args.activity]):
                path=folder/f'noise-{i+1:02d}.json'
                invoke('exercise_4a.py',['--coupling',c,'--t1-us',t1,'--output',path],folder/f'physics-{i+1:02d}.log')
                paths.append(path)
                print(f"Saved model {i+1}: {path}",flush=True)
        for i,path in enumerate(paths):
            model=read_model(path);models.append(model)
            if args.activity not in ['lifetime-comparison','coupling-comparison']:
                destination=folder/f'maxcut-{i+1:02d}.json'
                invoke('exercise_4b.py',['--noise-model',path,'--output',destination,'--shots',args.shots,
                                       '--seed',args.seed,'--target',args.target],folder/f'algorithm-{i+1:02d}.log')
                applications.append(json.loads(destination.read_text()))
                print(f"Saved max-cut result {i+1}: {destination}",flush=True)
        export(folder,args.activity,models,applications)
        manifest['status']='complete'
    except Exception as error:
        manifest.update(status='failed',error=str(error))
        raise
    finally:
        manifest['elapsed_seconds']=time.perf_counter()-started
        (folder/'manifest.json').write_text(json.dumps(manifest,indent=2))


if __name__=='__main__':main()
