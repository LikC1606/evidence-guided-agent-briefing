#!/usr/bin/env python3
"""Standalone plots from the frozen EEG diagnostic; no fitting or model calls."""

import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


OUT = Path(__file__).resolve().parent / 'results/prior_eeg_admission_raw'


def main():
    data = json.loads((OUT / 'repetition_diagnostic.json').read_text())
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False,
                         'axes.spines.right': False, 'pdf.fonttype': 42})
    colors = {'channel': '#b45b3a', 'full': '#3c7a91', 'centered_full': '#35805c'}
    labels = {'channel': 'Channel ridge', 'full': 'Full ridge', 'centered_full': 'Centered full ridge'}
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    for ax, direction in zip(axes, ['01_to_03', '03_to_01']):
        curves = [c for c in data['curves'] if c['direction'] == direction]
        for c in curves:
            ax.plot([r['repetitions'] for r in c['curve']],
                    [r['root_expected_normalized_mse'] for r in c['curve']],
                    marker='o', markersize=4, lw=1.8, color=colors[c['kind']], label=labels[c['kind']])
        template = curves[0]['curve'][0]['template_normalized_rmse']
        ax.axhline(template, color='#414141', linestyle='--', lw=1.5, label='Input-independent template')
        centered = next(c for c in curves if c['kind'] == 'centered_full')
        cross = centered['template_crossing_repetition_count']
        ax.annotate(f'Crossing: {cross:.1f} repetitions', xy=(cross, template),
                    xytext=(10, .44), arrowprops=dict(arrowstyle='->', color='#414141'), fontsize=9)
        ax.set_xscale('log', base=2)
        ax.set_xticks([1, 2, 4, 8, 16, 32, 80], ['1', '2', '4', '8', '16', '32', '80'])
        ax.set_xlabel('Source repetitions averaged (target fixed at 80)')
        ax.set_title(direction.replace('_to_', ' to ').replace('01', 'Sub01').replace('03', 'Sub03'))
        ax.grid(axis='y', color='#e0e0e0', lw=.6)
        ax.set_ylim(.24, .53)
    axes[0].set_ylabel('Square root of expected normalized MSE')
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc='lower center', ncol=2, frameon=False, fontsize=9)
    fig.subplots_adjust(bottom=.27, wspace=.12, left=.08, right=.98, top=.9)
    fig.savefig(OUT / 'source_repetition_boundary.png', dpi=180)
    fig.savefig(OUT / 'source_repetition_boundary.pdf')
    print(json.dumps(dict(figure=str(OUT / 'source_repetition_boundary.png'))))


if __name__ == '__main__':
    main()
