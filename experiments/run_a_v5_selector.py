#!/usr/bin/env python3
"""A v5 retrospective candidate-specific endpoint selection.

This is a record-leave-one-out diagnostic over C v5 endpoints. Candidate
features include post-estimator diagnostics, so the experiment is an upper-bound
selector study, not a cheap online gate or a statistical safety certificate.
"""
from __future__ import annotations
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.metrics import mean_squared_error, roc_auc_score

ROOT=Path(__file__).resolve().parents[1]
CANDIDATES=[
 'fixed_mask_a0.5','fixed_mask_a1','hyst_i3_o4_a0.5','hyst_i3_o4_a1',
 'primary_ransac_a05','primary_ransac_a1','legacy_contrast_ransac',
 'legacy_robust_ransac','post_c2_j0.8_fb1','extra_ransac_144']
NUM=['alpha','inliers','base_inliers','inlier_delta','inlier_ratio','jaccard_vs_baseline',
     'count_difference','same_hypothesis','pnp_equivalent_calls','seconds']
CAT=['method']


def build_table(path):
    df=pd.read_csv(path)
    base=df[df.method=='no_correction'][['sequence','pair','label_seed','sampler_seed','pose_loss','inliers']].rename(columns={'pose_loss':'base_loss','inliers':'base_inliers'})
    d=df[df.method.isin(CANDIDATES)].merge(base,on=['sequence','pair','label_seed','sampler_seed'],how='inner')
    d=d[d.reference_valid.astype(bool)].copy()
    d['loss']=d.pose_loss.fillna(1.);d['base_loss']=d.base_loss.fillna(1.);d['gain']=d.base_loss-d.loss
    d['harm']=(d.gain<0).astype(int)
    d['jaccard_vs_baseline']=d.get('jaccard_vs_baseline',np.nan)
    d['count_difference']=d.get('count_difference',np.nan)
    d['same_hypothesis']=d.get('same_hypothesis',np.nan)
    d['pnp_equivalent_calls']=d.pnp_equivalent_calls.astype(float)
    d['inlier_delta']=d.inliers-d.base_inliers
    d['inlier_ratio']=d.inliers/np.maximum(d.base_inliers,1)
    # Physical-pair/candidate aggregates across label/sampler replicates.
    agg={k:'mean' for k in NUM if k not in ('same_hypothesis',)}
    agg.update(gain='mean',harm='mean',base_loss='mean',loss='mean')
    p=d.groupby(['sequence','split','pair','method'],as_index=False).agg(agg)
    p['same_hypothesis']=d.groupby(['sequence','split','pair','method'])['same_hypothesis'].mean().values
    return p


def preprocessor():
    num=Pipeline([('impute',SimpleImputer(strategy='constant',fill_value=0.)),('scale',StandardScaler())])
    cat=OneHotEncoder(handle_unknown='ignore')
    return ColumnTransformer([('num',num,NUM),('cat',cat,CAT)])


def fit_regressor(kind,x,y):
    if kind.startswith('ridge'):
        alpha=float(kind.split('_')[1]); model=Ridge(alpha=alpha)
    elif kind=='rf': model=RandomForestRegressor(n_estimators=300,max_depth=5,min_samples_leaf=8,random_state=17,n_jobs=1)
    elif kind=='hgb': model=HistGradientBoostingRegressor(max_iter=150,max_depth=3,learning_rate=.05,l2_regularization=1.,random_state=19)
    else: raise ValueError(kind)
    pipe=Pipeline([('prep',preprocessor()),('model',model)]);pipe.fit(x,y);return pipe


def fit_harm(x,y):
    pipe=Pipeline([('prep',preprocessor()),('model',LogisticRegression(C=.3,class_weight='balanced',max_iter=2000,random_state=23))])
    pipe.fit(x,y);return pipe


def select_record(test,pred,policy,calibration=None,harm_prob=None):
    t=test.copy();t['pred']=pred
    if calibration is None: calibration={m:0. for m in CANDIDATES}
    t['lcb']=t.pred-t.method.map(calibration).fillna(max(calibration.values()) if calibration else 0.)
    if harm_prob is not None:t['harm_prob']=harm_prob
    choices=[]
    for (seq,pair),g in t.groupby(['sequence','pair']):
        score='pred' if policy=='mean' else 'lcb'
        eligible=g
        if policy=='harm_gate':eligible=g[(g.harm_prob<=.2)&(g.pred>0)]
        if len(eligible):
            best=eligible.loc[eligible[score].idxmax()]
            if best[score]>0:choices.append(best);continue
        choices.append(pd.Series({'sequence':seq,'pair':pair,'method':'no_correction','gain':0.,'harm':0.,'base_loss':g.base_loss.iloc[0],'loss':g.base_loss.iloc[0],'pred':0.,'lcb':0.}))
    return pd.DataFrame(choices)


def summarize(chosen,test,model,policy):
    # Oracle among candidate set plus no action.
    oracle=test.groupby(['sequence','pair']).gain.max().clip(lower=0)
    c=chosen.set_index(['sequence','pair'])
    aligned=oracle.to_frame('oracle').join(c[['gain','harm','method']],how='left').fillna({'gain':0,'harm':0,'method':'no_correction'})
    base=test.groupby(['sequence','pair']).base_loss.first()
    return {'heldout_record':test.sequence.iloc[0],'model':model,'policy':policy,'pairs':len(aligned),
            'gain_fraction':float(aligned.gain.sum()/max(base.sum(),1e-30)),
            'action_fraction':float((aligned.method!='no_correction').mean()),
            'conditional_harm':float(aligned.loc[aligned.method!='no_correction','harm'].mean()) if (aligned.method!='no_correction').any() else None,
            'overall_harm':float(aligned.harm.mean()),
            'oracle_gain_fraction':float(aligned.oracle.sum()/max(base.sum(),1e-30)),
            'regret_fraction':float((aligned.oracle-aligned.gain).sum()/max(base.sum(),1e-30)),
            'wins':int((aligned.gain>0).sum()),'losses':int((aligned.gain<0).sum()),
            'selected_methods':aligned.method.value_counts().to_dict()}


def main():
    out=ROOT/'results'/'v5_a';out.mkdir(parents=True,exist_ok=True)
    data=build_table(ROOT/'results'/'v5_c'/'evaluation_rows_all.csv')
    records=sorted(data.sequence.unique())
    models=['ridge_1','ridge_10','ridge_100','hgb']
    results=[];pred_rows=[]
    for held in records:
        print(json.dumps({'A_v5':'record','heldout':held}),flush=True)
        train=data[data.sequence!=held].copy();test=data[data.sequence==held].copy()
        # Best fixed candidate using training aggregate.
        fixed=train.groupby('method').gain.sum().idxmax()
        fixed_test=test[test.method==fixed].copy(); fixed_test['pred']=1.;
        fixed_chosen=fixed_test
        results.append(summarize(fixed_chosen,test,'best_fixed_'+fixed,'fixed'))
        for kind in models:
            print(json.dumps({'A_v5':'model','heldout':held,'model':kind}),flush=True)
            reg=fit_regressor(kind,train[NUM+CAT],train.gain)
            ptrain=reg.predict(train[NUM+CAT]);ptest=reg.predict(test[NUM+CAT])
            # Candidate-specific 90th percentile under-prediction margin.
            tmp=train[['method']].copy();tmp['under']=ptrain-train.gain.values
            calib={m:max(0.,float(g.under.quantile(.9))) for m,g in tmp.groupby('method')}
            harm=fit_harm(train[NUM+CAT],train.harm.astype(int))
            hprob=harm.predict_proba(test[NUM+CAT])[:,1]
            try: auc=roc_auc_score(test.harm.astype(int),hprob) if test.harm.nunique()>1 else None
            except ValueError: auc=None
            for policy in ('mean','lcb','harm_gate'):
                chosen=select_record(test,ptest,policy,calib,hprob)
                r=summarize(chosen,test,kind,policy);r['test_harm_auc']=auc;r['train_rmse']=float(mean_squared_error(train.gain,ptrain)**.5);r['test_rmse']=float(mean_squared_error(test.gain,ptest)**.5);results.append(r)
            for pos,(_,row) in enumerate(test.iterrows()):
                pred_rows.append({'heldout_record':held,'model':kind,'sequence':row.sequence,'pair':row.pair,'method':row.method,'gain':row.gain,'prediction':float(ptest[pos]),'harm_probability':float(hprob[pos]),'calibration_margin':calib[row.method]})
            import gc; del reg,harm; gc.collect()
    pd.DataFrame(results).to_csv(out/'loro_results.csv',index=False)
    pd.DataFrame(pred_rows).to_csv(out/'loro_predictions.csv',index=False)
    # Aggregate record-equal summaries.
    r=pd.DataFrame(results)
    agg=r.groupby(['model','policy']).agg(record_equal_gain=('gain_fraction','mean'),record_median_gain=('gain_fraction','median'),worst_record_gain=('gain_fraction','min'),record_equal_harm=('overall_harm','mean'),record_equal_action=('action_fraction','mean'),record_equal_regret=('regret_fraction','mean'),records=('heldout_record','count')).reset_index()
    agg.to_csv(out/'summary.csv',index=False)
    (out/'completion.json').write_text(json.dumps({'records':records,'pair_candidate_rows':len(data),'models':models},indent=2)+'\n')
    print(agg.sort_values('record_equal_gain',ascending=False).head(20).to_string(index=False))
if __name__=='__main__':main()
