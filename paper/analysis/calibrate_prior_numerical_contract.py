"""Explicit task-import contract, preserving the closed interface check."""

from pathlib import Path

import calibrate_prior_numerical_delivery as core


if __name__ == '__main__':
    parent = core.OUT
    core.OUT = core.core.eeg.REPO / 'paper/analysis/results/prior_numerical_delivery_contract_raw'
    core.PROTOCOL = core.core.eeg.REPO / 'docs/prior-numerical-delivery-contract-protocol.md'
    core.TASK += ('\nExecution contract: import only numpy, scipy, sklearn, threadpoolctl, '
                  'math or warnings. Importing os is forbidden. Do not modify environment '
                  'variables. The execution runner sets numerical thread limits for you. '
                  'Use threadpoolctl if additional in-program thread control is needed.')
    original_write = core.write

    def write(path, value):
        if path.name == 'manifest.json':
            value['source_hashes'].update({str(Path(__file__).resolve()): core.sha(Path(__file__)),
                str(parent / 'analysis.json'): core.sha(parent / 'analysis.json')})
            value['parent_result_sha256'] = core.sha(parent / 'analysis.json')
        original_write(path, value)

    core.write = write
    core.main()
