# VSignal R2B — Full-Market Predictive Model Development Report (`r2-multiclass-model-v0.1`)

Accepted dataset: `vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`

## MULTINOMIAL_LOGISTIC_REGRESSION
### R2_LR_C_0_1
- WF1: log_loss=0.8309784705533326 accuracy=0.4865834314359459 balanced_accuracy=0.3356984973509627 macro_f1=0.29906965691731396 macro_pr_auc=0.3500132642897225
- WF2: log_loss=0.8075526461114847 accuracy=0.49324044395019734 balanced_accuracy=0.33752510068877467 macro_f1=0.2956648591795802 macro_pr_auc=0.3482723480889562
- mean: {'log_loss': 0.8192655583324087, 'accuracy': 0.4899119376930716, 'balanced_accuracy': 0.3366117990198687, 'macro_f1': 0.2973672580484471, 'macro_pr_auc': 0.34914280618933935, 'macro_roc_auc': 0.561510371557132}

### R2_LR_C_1
- WF1: log_loss=0.8309511442081132 accuracy=0.4864673663731879 balanced_accuracy=0.33561990951662074 macro_f1=0.29903831661740277 macro_pr_auc=0.34996697626762985
- WF2: log_loss=0.8075271237737157 accuracy=0.4933276640282593 balanced_accuracy=0.33758721510635087 macro_f1=0.29581167097428185 macro_pr_auc=0.34829706302773333
- mean: {'log_loss': 0.8192391339909144, 'accuracy': 0.48989751520072355, 'balanced_accuracy': 0.3366035623114858, 'macro_f1': 0.2974249937958423, 'macro_pr_auc': 0.3491320196476816, 'macro_roc_auc': 0.5615592236091809}

### R2_LR_C_10
- WF1: log_loss=0.8309293894940109 accuracy=0.4865889583436963 balanced_accuracy=0.33567982002057534 macro_f1=0.2984786058385297 macro_pr_auc=0.3500440500685842
- WF2: log_loss=0.8075054911174411 accuracy=0.4927607335208565 balanced_accuracy=0.3371840177323035 macro_f1=0.2948924126007064 macro_pr_auc=0.3483319082898202
- mean: {'log_loss': 0.819217440305726, 'accuracy': 0.4896748459322764, 'balanced_accuracy': 0.3364319188764394, 'macro_f1': 0.29668550921961806, 'macro_pr_auc': 0.3491879791792022, 'macro_roc_auc': 0.5616563167334632}

**BEST_R2_LR_CONFIG = R2_LR_C_10**

## XGBOOST_MULTICLASS
### R2_XGB_D3_LR005
- WF1: log_loss=0.8306239247322083 accuracy=0.4896508652374083 balanced_accuracy=0.33869330363236566 macro_f1=0.31984229336913933 macro_pr_auc=0.3550257921156074
- WF2: log_loss=0.8056387305259705 accuracy=0.4975469353045071 balanced_accuracy=0.3416150806138922 macro_f1=0.32824340858623374 macro_pr_auc=0.35519483567009963
- mean: {'log_loss': 0.8181313276290894, 'accuracy': 0.4935989002709577, 'balanced_accuracy': 0.3401541921231289, 'macro_f1': 0.32404285097768654, 'macro_pr_auc': 0.3551103138928535, 'macro_roc_auc': 0.5729723647080962}

### R2_XGB_D3_LR010
- WF1: log_loss=0.8314236402511597 accuracy=0.4906291279092261 balanced_accuracy=0.33990335735564775 macro_f1=0.32740187239389296 macro_pr_auc=0.3555946455895571
- WF2: log_loss=0.8053733110427856 accuracy=0.4974488127166874 balanced_accuracy=0.3418259622194649 macro_f1=0.33204297388310494 macro_pr_auc=0.35670426457778204
- mean: {'log_loss': 0.8183984756469727, 'accuracy': 0.49403897031295674, 'balanced_accuracy': 0.3408646597875563, 'macro_f1': 0.329722423138499, 'macro_pr_auc': 0.3561494550836696, 'macro_roc_auc': 0.5748592043786025}

### R2_XGB_D5_LR005
- WF1: log_loss=0.8314059376716614 accuracy=0.49242537292810046 balanced_accuracy=0.3412210455133384 macro_f1=0.32934783264986695 macro_pr_auc=0.357048490507873
- WF2: log_loss=0.8053627610206604 accuracy=0.4973452388739888 balanced_accuracy=0.3418138109619977 macro_f1=0.33264903804072415 macro_pr_auc=0.357472137674865
- mean: {'log_loss': 0.8183843493461609, 'accuracy': 0.4948853059010446, 'balanced_accuracy': 0.34151742823766806, 'macro_f1': 0.33099843534529555, 'macro_pr_auc': 0.35726031409136905, 'macro_roc_auc': 0.5760052953526411}

### R2_XGB_D5_LR010
- WF1: log_loss=0.836288571357727 accuracy=0.4893468853111373 balanced_accuracy=0.339412308145947 macro_f1=0.3300302692074399 macro_pr_auc=0.35402257710615087
- WF2: log_loss=0.8063043355941772 accuracy=0.49784130306796626 balanced_accuracy=0.34234883263248755 macro_f1=0.3348562328917733 macro_pr_auc=0.35765967669392823
- mean: {'log_loss': 0.8212964534759521, 'accuracy': 0.4935940941895518, 'balanced_accuracy': 0.34088057038921726, 'macro_f1': 0.3324432510496066, 'macro_pr_auc': 0.35584112690003955, 'macro_roc_auc': 0.5738846385043936}

**BEST_R2_XGB_CONFIG = R2_XGB_D3_LR005**

## Preferred R2 model
family=XGBOOST_MULTICLASS config=R2_XGB_D3_LR005 policy=TOP_10

## Concentration diagnostics (by symbol/timeframe/predicted side)
- WF1: by_predicted_side={'BUY': 0.3773112899717207, 'SELL': 0.6226887100282793} warnings=[]
- WF2: by_predicted_side={'BUY': 0.37262637068734955, 'SELL': 0.6273736293126504} warnings=[]

## Predictive development gate
criteria: {'A': True, 'B': True, 'C': False, 'D': True, 'E': True, 'F': True}
disposition: **NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH**

No profitability claim. No economic strategy was optimized.
2025 model performance consumed: NO
2026 external holdout accessed: NO
