# References and dependency notes

This repository uses the following projects as architecture, runtime or research references rather than copying their code:

- NVIDIA `DeepStream`: current unified DeepStream sources, applications, Service Maker and tools.
- NVIDIA `deepstream_python_apps`: legacy Python sample applications; useful for concepts, but the bindings are deprecated for new work.
- `mikel-brostrom/boxmot`: maintained tracker facade, tracker implementations and evaluation workflows.
- `DerKevinRiehl/sumoITScontrol`: reproducible SUMO traffic-controller implementations and variance-aware evaluation ideas.
- `JonathonLuiten/TrackEval`: standard tracking metric implementation.
- CVAT: annotation and review workflow.

Pin exact package/runtime versions in a release lock file and preserve model/dataset licenses separately from the Apache-2.0 application source.
