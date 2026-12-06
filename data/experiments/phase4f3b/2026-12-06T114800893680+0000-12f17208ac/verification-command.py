
import json
from pathlib import Path
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.index_pipeline import verify_release
from app.benchmark_data.pilot import verify_pilot
from app.benchmark_data.pilot_refinement import protect_phase3d1
from app.benchmark_data.expansion import check_seal, load_completed
r=Path('data/benchmarks/academic-multidomain-v1')
a=Path(r'C:\Users\ashir\research-baselines\adaptive-rag-baseline-20261205-203516-867482-IST')
i=json.loads((r/'indexes/retrieval-minilm-v1/integrity-report.json').read_bytes())
for label,root,count in [('protected_historical_sha256',Path('.'),44),('phase0_archive_sha256',a,101),('phase2_current_sha256',Path('.'),15),('phase3b_current_sha256',r,72),('new_artifacts_sha256',r,39)]:
 assert len(i[label])==count
 for f,h in i[label].items(): assert file_sha256(root/f)==h,(label,f)
 print(label,count,flush=True)
for source,root,count in [(r/'SHA256SUMS.txt',r,50),(a/'SHA256SUMS.txt',a,101)]:
 parts=source.read_text(encoding='utf-8-sig').splitlines()
 assert len(parts)==count
 for line in parts:
  h,f=line.split('  ',1); assert file_sha256(root/f)==h,f
first=r/'expansion/first-100-v1'; second=r/'expansion/second-100-v1'
for root,count in ((first,54),(second,57)):
 assert len(check_seal(root))==count and len(load_completed(root))==10
 assert len(check_seal(root/'release'))==18
 print(root.name,count,'ten verified checkpoints',flush=True)
pilot=r/'pilot/pilot-v2';verify_pilot(pilot)
p=json.loads((pilot/'provenance.json').read_bytes())
assert protect_phase3d1(r)==p['pilot_v1_sha256']
assert file_sha256(Path('app/benchmark_data/pilot_refinement.py'))==p['builder_sha256']
archive=second/'provenance/expansion-first-100-v1.py'
assert file_sha256(archive)==json.loads((first/'completion-verification.json').read_bytes())['build_source_sha256']
assert file_sha256(Path('app/benchmark_data/expansion.py'))==json.loads((second/'completion-verification.json').read_bytes())['current_builder_sha256']
assert verify_release(r)['status']=='passed'
print('Both pilot releases, original PDFs and archive checksums, and Phase 3C reverified')

from app.benchmark_data.annotation import workspace
from app.benchmark_data.annotation_packet import review_snapshot
from app.benchmark_data.single_review import VERSION, report_for
v=workspace(r); n=v.with_name(VERSION)
assert len(check_seal(v))==22
catalog=json.loads((v/'inputs/catalog.json').read_bytes())
for name,digest in catalog['builder_provenance'].items():
 assert file_sha256(Path('app/benchmark_data')/name)==digest,name
assert check_seal(v/'inputs')==check_seal(n/'inputs')
o=review_snapshot(v); new=review_snapshot(n)
assert o[1:4]==new[1:4] and not new[1] and not new[2] and not new[3]
assert len(new[0])==250 and len(new[5]['records'])==20
print('human-review-v1 22; separate protocol input seals match; 250 candidates, 20 calibration, no judgment events')

run=Path('data/experiments/phase4d/2026-12-06T071019962344+0000-01e26082da')
review=run.parent.parent/'phase4d-review'/(run.name+'-workload-v2')
assert len(check_seal(run))==29 and len(check_seal(review))==4
bc=json.loads(Path('docs/phase4bc-verification.json').read_bytes())
for f,h in bc['created_files_sha256'].items(): assert file_sha256(Path(f))==h,f
for f,info in bc['modified_files'].items(): assert file_sha256(Path(f))==info['after_sha256'],f
for f,h in json.loads((run/'protected-verification.json').read_bytes())['created_source_sha256'].items():
 assert file_sha256(Path(f))==h,f
assert file_sha256(Path('app/evaluation/review_workload.py'))==json.loads((review/'manifest.json').read_bytes())['sampling_code_sha256']
print('Phase 4B/C code, Phase 4D run, review workload and all Phase 4D sources verified')

e=Path('data/experiments/phase4e/2026-12-06T072703701791+0000-b3971935c9')
assert len(check_seal(e))==66
p=json.loads((e/'protected-verification.json').read_bytes())
for f,h in p['created_source_sha256'].items(): assert file_sha256(Path(f))==h,f
print('Phase 4E seal and source hashes verified')

f=Path('data/experiments/phase4f1/2026-12-06T074601109781+0000-6750bc1d68')
assert len(check_seal(f))==20
for name,h in json.loads((f/'protected-verification.json').read_bytes())['created_source_and_test_sha256'].items():
 assert file_sha256(Path(name))==h,name
print('Phase 4F.1 seal and source hashes verified')

b=Path('data/experiments/phase4f1b/2026-12-06T075938443230+0000-8b3787ff94')
assert len(check_seal(b))==42
for f,h in json.loads((b/'protected-verification.json').read_bytes())['created_source_sha256'].items():
 assert file_sha256(Path(f))==h,f
print('Phase 4F.1B seal and source hashes verified')

q=Path('data/experiments/phase4f2/2026-12-06T081442811111+0000-c03d528b43')
assert len(check_seal(q))==27
for name,h in json.loads((q/'protected-verification.json').read_bytes())['created_source_sha256'].items():
 assert file_sha256(Path(name))==h,name
print('Phase 4F.2 seal and source hashes verified')

f3a = Path("data/experiments/phase4f3a/2026-12-06T112804391106+0000-9c40b348c3")
assert len(check_seal(f3a)) == 28
for relative, expected in json.loads((f3a / 'protected-verification.json').read_bytes())['created_source_sha256'].items():
    assert file_sha256(Path(relative)) == expected, relative
print('Phase 4F.3A: 28 sealed files and source hashes verified')
