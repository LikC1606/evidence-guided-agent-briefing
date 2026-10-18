# EGAB knowledge-extraction precision (routing) - before/after

```
 id problem                        needs                    v1 route                       ok  v2 route                           ok
 11 GADC_entanglement              quantum_info             quantum                        Y   quantum_info                       Y 
 57 1D_harmonic_oscillator_numerov numerical_ode_pde        quantum                        n   numerical_ode_pde                  Y 
 58 Tolman_Oppenheimer_Volkoff_sta astro_physics            stat_mech_md                   n   astro_physics                      Y 
 60 Widom_particle_insertion       stat_mech_md             stat_mech_md                   Y   stat_mech_md                       Y 
 63 Estimating_Stock_Option_Price  finance_mc               bio_chem                       n   finance_mc                         Y 
 64 GCMC                           stat_mech_md             stat_mech_md                   Y   stat_mech_md                       Y 
 65 GHZ_protocol_fidelity          quantum_info             quantum                        Y   quantum_info                       Y 
 66 kolmogorov_crespi_potential    molecular_potential      numerical_linear_algebra (default) n   molecular_potential                Y 
 68 helium_atom_dmc                qm_monte_carlo           stat_mech_md                   n   qm_monte_carlo                     Y 
 69 LEG_Dyson_equation_semi_infini many_body_response       numerical_linear_algebra (default) n   many_body_response                 Y 
 71 GADC_rev_coherent_info         quantum_info             quantum,bio_chem               Y   quantum_info                       Y 
 73 Xray_conversion_II             diffraction_crystallography solid_state                    Y   diffraction_crystallography        Y 

v2 precision@1: 12/12 (100%)   v2 top-2 recall: 12/12 (100%)
v1 'would the label be in the brief' (mapped): 6/12
```
