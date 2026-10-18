#!/usr/bin/env python3
"""Plot frozen main regimes and explicit post-hoc threshold sensitivity."""

import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


OUT = Path(__file__).resolve().parent / 'results/prior_eeg_condition_transfer_raw'


def main():
    data = json.loads((OUT / 'boundary_sensitivity.json').read_text())
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False,
                         'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), sharey=True)
    for ax, direction in zip(axes, ['02_to_04', '04_to_02']):
        rows = [r for r in data['curves'] if r['direction'] == direction]
        ax.plot([r['repetitions'] for r in rows],
                [r['policies']['unconditional_source']['root_expected_normalized_mse'] for r in rows],
                color='#397556', lw=2, label='Centered map (source recommendation)')
        template = rows[0]['template_root_expected_normalized_mse']
        ax.axhline(template, color='#505050', ls='--', lw=1.5, label='Target training template')
        ax.axvline(data['source_threshold'], color='#b45435', ls=':', lw=1.5, label='Frozen source threshold: 11')
        summary = next(s for s in data['summaries'] if s['direction'] == direction)
        cross = summary['retrospective_crossing']
        ax.axvline(cross, color='#397b98', ls='-.', lw=1.4, label='Retrospective target crossing')
        ax.axvspan(11, cross, color='#b45435', alpha=.13)
        ax.annotate(f'Target crossing: {cross:.1f}', xy=(cross, template), xytext=(19, template + .035),
                    arrowprops=dict(arrowstyle='->', color='#397b98'), fontsize=9)
        ax.set_xscale('log', base=2)
        ax.set_xticks([1, 2, 4, 8, 16, 32, 80], ['1', '2', '4', '8', '16', '32', '80'])
        ax.set_xlabel('Source repetitions averaged (target fixed at 80)')
        ax.set_title(direction.replace('_to_', ' to ').replace('02', 'Sub02').replace('04', 'Sub04'))
        ax.grid(axis='y', color='#e0e0e0', lw=.6)
        ax.set_ylim(.23, .34)
    axes[0].set_ylabel('Square root of expected normalized MSE')
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='lower center', ncol=2, frameon=False, fontsize=9)
    fig.subplots_adjust(bottom=.25, left=.08, right=.98, wspace=.12, top=.87)
    fig.suptitle('New-subject transfer: relation persists, threshold shifts', fontsize=11)
    fig.savefig(OUT / 'condition_transfer_boundary.png', dpi=180)
    fig.savefig(OUT / 'condition_transfer_boundary.pdf')
    print(str(OUT / 'condition_transfer_boundary.png'))


if __name__ == '__main__':
    main()
