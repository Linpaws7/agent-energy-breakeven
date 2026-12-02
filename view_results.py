import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Display saved experimental results and graphs")
    parser.add_argument("directory", type=Path, nargs="?", default=Path(__file__).resolve().parent / "results" / "trials_summary")
    args = parser.parse_args()
    directory = args.directory
    aggregate = directory / "trials_summary.json"
    single = directory / "summary.json"
    if aggregate.exists():
        data = json.loads(aggregate.read_text(encoding="utf-8"))
        print(f"Model: {data.get('model')} | Trials: {data['n_trials']}")
        print(f"{'Policy':<12} {'Accuracy':>12} {'Package J/success':>20}")
        for name, values in data['groups']['all'].items():
            acc = values.get('accuracy')
            energy = values.get('pkg_j_per_success')
            a = f"{acc['mean']:.1%}" if acc else 'N/A'
            e = f"{energy['mean']:.2f}" if energy else 'N/A'
            print(f"{name:<12} {a:>12} {e:>20}")
    elif single.exists():
        data = json.loads(single.read_text(encoding="utf-8"))
        print(f"{'Policy':<12} {'Accuracy':>12} {'Package J/success':>20}")
        for name, values in data['groups']['all'].items():
            acc = values.get('accuracy')
            energy = values.get('pkg_j_per_success')
            a = f"{acc:.1%}" if acc is not None else 'N/A'
            e = f"{energy:.2f}" if energy is not None else 'N/A'
            print(f"{name:<12} {a:>12} {e:>20}")
    else:
        parser.error(f"No result summary found in {directory}")
    files = sorted(directory.glob('*.png'))
    if not files:
        print('No saved plots found.')
        return
    import matplotlib.pyplot as plt
    for path in files:
        img = plt.imread(path)
        h, w = img.shape[:2]
        fig, ax = plt.subplots(figsize=(min(12, w / 140), min(8, h / 140)))
        ax.imshow(img)
        ax.set_axis_off()
        fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
        print(path.resolve())
    if plt.get_backend().lower() in ('agg', 'pdf', 'svg', 'ps', 'cairo', 'template'):
        print('No interactive graphical backend is available. Open the saved PNG files listed above.')
        plt.close('all')
    else:
        plt.show()


if __name__ == '__main__':
    main()
