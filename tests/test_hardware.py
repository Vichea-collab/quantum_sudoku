from qsudoku.classical_solver import puzzle as p
from qsudoku.simulation.hardware import device_experiment
from qsudoku.simulation.noise import noise_problem

PROBLEM = noise_problem(p.PRESETS["Easy"][0])


def test_device_model_noise_lowers_success_but_beats_random_guessing():
    exp = device_experiment(PROBLEM, rounds=(0, 3))
    k0, k3 = exp.runs
    assert k0.shots == k3.shots == 1024
    assert k0.two_qubit_gates == 0 < k3.two_qubit_gates
    assert k0.success(PROBLEM, k0.noisy) < 0.2 < k3.success(PROBLEM, k3.noisy)
    assert k3.success(PROBLEM, k3.noisy) < k3.success(PROBLEM, k3.ideal)


def test_device_experiment_reports_the_device_it_modelled():
    assert device_experiment(PROBLEM, rounds=(1,)).backend_name.startswith("fake_")


def test_device_experiment_defaults_to_rounds_zero_to_three():
    assert [r.rounds for r in device_experiment(PROBLEM).runs] == [0, 1, 2, 3]
