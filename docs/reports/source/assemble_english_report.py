from pathlib import Path
import re, json, shutil, hashlib

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
OUT.mkdir(exist_ok=True)

def read(name):
    return (ROOT / name).read_text(encoding='utf-8').strip()

def split_at(text, marker):
    at = text.index(marker)
    return text[:at].strip(), text[at:].strip()

opening = read('english_report_opening.md')
data, data_tail = split_at(read('english_report_data.md'), '## 7.')
evaluation, data_tail = split_at(data_tail, '## Appendix A.')
appendix_a, appendix_e = split_at(data_tail, '## Appendix E.')
methods = read('english_report_methods.md')
results = read('english_report_results.md')
closing = read('english_report_closing.md')
references = read('english_report_references.md')
appendix_b = read('english_report_derivations.md')
appendix_c = read('english_report_appendix_c.md')
appendix_d = read('english_report_appendix_d.md')
appendices_fgh = read('english_report_appendices_fgh.md')

def normalize_headings(text):
    return re.sub(r'(?m)^(#{2,}) ', lambda m: m[1][1:]+' ', text)

data, evaluation, methods, appendix_a, appendix_b, appendix_e = [
    normalize_headings(x) for x in [data, evaluation, methods, appendix_a, appendix_b, appendix_e]
]

source = '\n\n'.join([opening, data, methods, evaluation, results, closing,
    references, appendix_a, appendix_b, appendix_c, appendix_d, appendix_e, appendices_fgh]) + '\n'

changes = []
def replace(old, new, reason, count=None):
    global source
    n = source.count(old)
    if count is not None and n != count:
        raise ValueError(f'Expected {count}, found {n}: {old[:90]}')
    if n:
        source = source.replace(old, new)
        changes.append({'change':reason, 'occurrences':n})

replace('Ordinary harm uses an increase exceeding \\(10^{-12}\\); severe harm uses \\(L(a)>L(N)+0.001\\).',
        'Historical physical-pair summaries classify ordinary harm after averaging repeats, using gain below \\(-10^{-12}\\). The current selector counts any strictly positive loss increase over N; ordinary-harm rates are therefore not directly interchangeable across these summaries. Severe harm uses \\(L(a)>L(N)+0.001\\).',
        'Distinguished historical harm tolerance from current strictly positive loss increase.',1)
replace('| Endpoint loss | Composed chronological transforms', '| Executed-policy endpoint loss | Composed chronological transforms',
        'Limited the recording-balanced endpoint definition to executed-policy evaluation.',1)
replace('| Value ranking | First action followed by M, among eligible starts | Distinct from the executed policy\'s later choices |',
        '| Value ranking | First action followed by M, among eligible starts | Pooled eligible windows; H5 n=2,341 and H10 n=2,291; distinct from later executed-policy choices |',
        'Specified pooled first-action value denominators.',1)
replace('P100 preserved the baseline mask and hypothesis', "P100 kept N's inlier mask and inherited its hypothesis identifier",
        'Separated inherited hypothesis identifiers from independently selected hypotheses.',1)
replace('A contrast \\(C_N\\) removes nuisance when \\(C_NN_\\nu=0\\).',
        'Let the rows of \\(C_N\\) form a basis for the full left null space of \\(N_\\nu\\), so \\(C_NN_\\nu=0\\).',
        'Specified a complete nuisance-removing contrast for the estimability criterion.',1)
replace('After applying a nuisance-removing contrast, estimability requires',
        'After applying this complete nuisance-removing contrast, estimability requires',
        'Carried the complete-contrast condition into the derivation.',1)
replace('The zero-uncertainty case returns to the nominal expression without unnecessary inflation.',
        'The implementation handles \\(r=0\\) separately, returning \\(\\overline\\Sigma+\\rho^2 b_0b_0^\\top\\), and returns \\(\\overline\\Sigma\\) when \\(\\rho=0\\). These branches avoid applying the inflated expression at the zero-uncertainty boundary.',
        'Clarified the implemented zero-uncertainty boundary branches.',1)
replace('Within this specified linear estimator class, the minimax objective is',
        'For a positive semidefinite output-loss metric \\(W_C\\), the minimax objective within this specified linear estimator class is',
        'Defined the output metric and its positive-semidefinite condition before use.',1)
replace('To estimate a required functional \\(L\\beta\\),',
        'In the C derivation, \\(L\\) is a linear target map, distinct from the pose-loss function \\(L(T,T_{\\mathrm{ref}})\\). To estimate a required functional \\(L\\beta\\),',
        'Distinguished the local target-map notation from the pose-loss function.',1)
replace('Table C.1. Full sparse-method pair results.',
        'Table C.1. Full sparse-method pair results. Gains are relative to N.',
        'Specified the baseline for the complete pair-result table.',1)
replace('Table 3.1. Current recording inventory. Every identifier has the prefix `rgbd_dataset_freiburg3_`. Failures refer to the current canonical N baseline, not the acquisition-readiness solver.',
        'Table 3.1. Current recording inventory. Every identifier has the prefix `rgbd_dataset_freiburg3_`. Failures refer to the current canonical N baseline, not the acquisition-readiness solver. [E23][E27]',
        'Linked current recording-level failures directly to their candidate and selection evidence.',1)
replace('Table C.2. Full sparse-method segment and runtime results. These segment errors restart after failure or missing reference.',
        'Table C.2. Full sparse-method segment and runtime results. These segment errors restart after failure or missing reference. Reduction columns are recording-equal averages of recording-specific relative reductions against N; they are not ratios calculated from the mean RMSE columns.',
        'Distinguished averages of recording-relative RMSE reductions from ratios of mean RMSE.',1)

replace('Table 1 separates', 'Table 2.1 separates', 'Applied section-based table numbering.',1)
replace('Table 1. Contributions', 'Table 2.1. Contributions', 'Applied section-based table numbering.',1)
replace('| Candidate | Pixel modification | Geometry operation and interpretation |',
        'Table 5.1. Candidate actions and the geometric operation controlled by each comparison.\n\n| Candidate | Pixel modification | Geometry operation and interpretation |',
        'Added an explicit candidate-table caption.',1)
replace('| Layer | Project-specific implementation | External numerical functionality |',
        'Table 6.1. Implementation responsibilities and external numerical functionality.\n\n| Layer | Project-specific implementation | External numerical functionality |',
        'Added an explicit implementation-table caption.',1)

# Use lowercase h consistently for horizon; H remains an action and a local design matrix.
for old,new in [('V_H','V_h'),('^{H-1}','^{h-1}'),('exactly H chronological','exactly h chronological'),
                ('For horizons \\(H\\in\\{3,5,10\\}\\)', 'For horizons \\(h\\in\\{3,5,10\\}\\)'),
                ('\\(H-1\\)', '\\(h-1\\)')]:
    replace(old,new,'Standardized the horizon symbol without changing action H or the design matrix H.')
replace('For horizon H', 'For horizon h', 'Standardized horizon prose.')
replace('\\overline g', '\\bar g', 'Standardized the mean relative-gain symbol.')
replace('g_{\\rm mean}', 'g_{\\mathrm{mean}}', 'Used portable native-equation markup for the mean-loss gain symbol.',1)
replace('\\mid h]\\le\\eta^2\\).',
        '\\mid\\mathcal I]\\le\\eta^2\\), where \\(\\mathcal I\\) denotes the state information on which the moment model is conditioned.',
        'Distinguished conditioning information from the horizon symbol.',1)

# Avoid repeating the complete loss definition in the evaluation chapter.
old='For a reference-covered valid estimate,\n\n\\[\nL=\\|\\Delta t\\|_2^2+0.1\\theta(\\Delta R)^2,\n\\]\n\nwhere translation is in metres and the principal rotation angle is in radians.'
new='Pair and endpoint evaluation use the composite loss defined in Section 4.1, with squared translation in meters and squared principal rotation angle in radians.'
replace(old,new,'Kept the loss equation in one primary location and cross-referenced its evaluation use.',1)

for old,new in [('metres','meters'),('centred','centered'),('centring','centering'),('centres','centers'),
                ('two-neighbour','two-neighbor'),('Current head numerical worker','Current model numerical worker'),
                ('Current head and selection configuration','Current model and selection configuration'),
                ('current head evaluation','current learned-model evaluation'),
                ('current learned-head study','current risk and value study'),
                ('current head study','current risk and value study'),
                ('current maintenance snapshot','current maintenance snapshot')]:
    if old != new: replace(old,new,'Standardized English spelling or replaced an internal stage label with its function.')

# Long displays are broken into mathematically equivalent aligned expressions.
replace('\\Delta(Q)=2\\operatorname{tr}(AQ)\n-\\operatorname{tr}(S_GQM_zQ),\\qquad\nA=-\\operatorname{sym}(CWG),\\quad S_G=G^\\top WG,',
        '\\begin{aligned}\n\\Delta(Q)&=2\\operatorname{tr}(AQ)-\\operatorname{tr}(S_GQM_zQ),\\\\\nA&=-\\operatorname{sym}(CWG),\\qquad S_G=G^\\top WG.\n\\end{aligned}',
        'Broke a long display into aligned lines for Word and PDF.')
replace('R_{\\mathrm{gate}}=\\min_{a\\in\\mathcal A_{\\mathrm{allowed}}}L_a\n-\\min_{a\\in\\mathcal A_{\\mathrm{legal}}}L_a,\n\\qquad\nR_{\\mathrm{selection}}=L_{a_{\\mathrm{chosen}}}\n-\\min_{a\\in\\mathcal A_{\\mathrm{allowed}}}L_a.',
        '\\begin{aligned}\nR_{\\mathrm{gate}}&=\\min_{a\\in\\mathcal A_{\\mathrm{allowed}}}L_a-\\min_{a\\in\\mathcal A_{\\mathrm{legal}}}L_a,\\\\\nR_{\\mathrm{selection}}&=L_{a_{\\mathrm{chosen}}}-\\min_{a\\in\\mathcal A_{\\mathrm{allowed}}}L_a.\n\\end{aligned}',
        'Broke the two diagnostic-regret formulas into aligned lines.')
replace('V_h(t,a)=\nL\\!\\left(\\prod_{j=0}^{h-1}T^M_{t+j},\\prod_{j=0}^{h-1}T^{\\mathrm{ref}}_{t+j}\\right)\n-L\\!\\left(T^a_t\\prod_{j=1}^{h-1}T^M_{t+j},\\prod_{j=0}^{h-1}T^{\\mathrm{ref}}_{t+j}\\right).',
        '\\begin{aligned}\nV_h(t,a)&=L\\!\\left(\\prod_{j=0}^{h-1}T^M_{t+j},\\prod_{j=0}^{h-1}T^{\\mathrm{ref}}_{t+j}\\right)\\\\\n&\\quad-L\\!\\left(T^a_t\\prod_{j=1}^{h-1}T^M_{t+j},\\prod_{j=0}^{h-1}T^{\\mathrm{ref}}_{t+j}\\right).\n\\end{aligned}',
        'Broke the first-action target into aligned lines without changing its definition.',1)

headings = {
    '# 3. Data and Evidence Lineage':'# 3 Data and evidence lineage {#data}',
    '# 4. Mathematical Foundations of A/B/C':'# 4 Mathematical foundations of A B and C {#foundations}',
    '# 5. Candidate Generation and Risk-Value Selection':'# 5 Candidate generation and risk and value selection {#selection}',
    '# 6. Implementation and Technical Capabilities':'# 6 Implementation and technical capabilities {#implementation}',
    '# 7. Experimental Design and Evaluation Validity':'# 7 Experimental design and evaluation validity {#evaluation}',
    '# 8. Experimental Results':'# 8 Experimental results {#results}',
    '# 9. Interpretation, Validation Status, and Limitations':'# 9 Interpretation validation status and limitations {#interpretation}',
    '# Appendix A. Exact Configuration':'# Appendix A Exact configuration {#appendices}',
    '# Appendix B. Mathematical Derivation Checks':'# Appendix B Mathematical derivation checks',
    '# Appendix E. Reproducibility Procedure and Verification Status':'# Appendix E Reproducibility procedure and verification status',
}
for old,new in headings.items(): replace(old,new,'Normalized section hierarchy and added navigable section identifiers.',1)
appendix_titles={
    'b':'Mathematical derivation checks', 'c':'Detailed numerical summaries',
    'd':'Source identity and model lineage', 'e':'Reproducibility procedure and verification status',
    'f':'Historical development and negative results', 'g':'Representative-case evidence',
    'h':'Evidence availability and interpretation checks'}
for letter,title in appendix_titles.items():
    source=source.replace(f'# Appendix {letter.upper()} {title}',f'# Appendix {letter.upper()} {title} {{#appendix-{letter}}}')
entries=[('Abstract','abstract'),('Executive assessment','executive-assessment'),
         ('Notation and terminology','notation-and-terminology'),
         ('1 Problem definition and development objectives','problem'),
         ('2 Related research and contributions','related'),('3 Data and evidence lineage','data'),
         ('4 Mathematical foundations of A B and C','foundations'),
         ('5 Candidate generation and risk and value selection','selection'),
         ('6 Implementation and technical capabilities','implementation'),
         ('7 Experimental design and evaluation validity','evaluation'),
         ('8 Experimental results','results'),
         ('9 Interpretation validation status and limitations','interpretation'),
         ('10 Further development and extension','future'),('11 Conclusions','conclusions'),
         ('References and project evidence','references'),('Appendix A Exact configuration','appendices')]
entries.extend((f'Appendix {k.upper()} {v}',f'appendix-{k}') for k,v in appendix_titles.items())
contents='# Contents\n\n'+'\n\n'.join(f'[{title}](#{anchor})' for title,anchor in entries)+'\n\n'
source=re.sub(r'# Contents\n.*?(?=# Notation and terminology)',lambda _:contents,source,flags=re.S)

manifest = json.loads((ROOT/'english_report_assets/figure_manifest.json').read_text())
figs = manifest['figures']
def figure(i):
    f = figs[i-1]
    caption = f['caption'].replace('H=3,5,10','h=3,5,10')
    return '\n\n![](figures/'+f['id']+'.png){width=6.8in}\n\nFigure '+str(i)+'. '+caption+' '+''.join('['+x+']' for x in f['source_ids'])+'\n\n'

source,n = re.subn(r'!\[Research scope and implemented connections\..*?\]\(figures/figure_01_scope\.png\)',figure(1).strip(),source)
assert n == 1
placements = {
    2:'## 3.4 Access and evidence boundaries',
    3:'## 5.4 Action risk and empirical admission',
    4:'## 5.6 Cost, fallback, and the limits of diagnostic regret',
    5:'The eight-action reference-based pair oracle achieved',
    6:'Table 8.6. Risk evaluation.',
    7:'## 8.5 Traceable cases: admission failure and horizon-dependent benefit',
    8:'# 9 Interpretation validation status and limitations {#interpretation}'
}
for i,marker in placements.items():
    assert source.count(marker)==1, marker
    source=source.replace(marker,figure(i)+marker)

# Normalize source ranges and make all evidence citations internally navigable.
def expand_range(m):
    prefix=m[1]; start=int(m[2]); stop=int(m[3])
    return ''.join(f'[{prefix}{i:02d}]' for i in range(start,stop+1))
source=re.sub(r'\[([ER])(\d{2})[–-](?:[ER])?(\d{2})\]',expand_range,source)
source=re.sub(r'\[([ER]\d{2})\](?!\()',lambda m:f'[[{m[1]}]](#{m[1].lower()})',source)
source=source.replace(')[[', ') [[')
source=re.sub(r'\n{3,}','\n\n',source)

out_file=OUT/'SLAM_ABC_Comprehensive_Technical_Report_EN.md'
out_file.write_text(source,encoding='utf-8')
fig_out=OUT/'figures'
fig_out.mkdir(exist_ok=True)
for p in (ROOT/'english_report_assets/figures').glob('*'):
    shutil.copy2(p,fig_out/p.name)

report = {
    'source_words':len(source.split()),
    'sections':re.findall(r'^# (.+)$',source,re.M),
    'tables':len(re.findall(r'^\|\s*[-:]',''.join(x+'\n' for x in source.splitlines()),re.M)),
    'figures':len(re.findall(r'^Figure \d+\.',source,re.M)),
    'new_scientific_experiments':False,
    'code_or_frozen_result_changes':False,
    'final_source_sha256':hashlib.sha256(out_file.read_bytes()).hexdigest(),
}
(ROOT/'report_structure.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k!='changes'},indent=2))
