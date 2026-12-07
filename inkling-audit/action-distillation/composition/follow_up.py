"""Test two supported combinations selected by the executable atomic replay."""
import screen as base
from collect import dump, load
from shell_recheck import one
import tinker

OUT=base.OUT


def combos(atoms,pairs):
    code=[]
    before,req,_,_=atoms["store-catalog-read"]
    refs=before["operation_units"]+atoms["store-schema-read"][0]["operation_units"]
    c,x=base.retask(before,req,"compose-preview-backed-retrieval",
        "Inspect both the deployed Preview Store backend and its bootstrap schema. Identify how the lookup works and which SQL column holds the key. Leave the code unchanged.",
        refs,"command-composition")
    code.append(base.state(base.archive(c,x),x,"pair",parts=("store-catalog-read","store-schema-read")))
    before,req,_,_=pairs["slate-routes-cli-and-csv-changed-arguments"]
    from environment import call, parsed
    other=atoms["route-zone-test-read"][0]
    test_name,test_args=parsed(other["operation_units"][0])
    test_args["filePath"]=test_args["filePath"].replace(other["incoming"],before["incoming"],1)
    refs=[before["operation_units"][1],call(test_name,test_args)]
    c,x=base.retask(before,req,"compose-csv-edit-test-read",
        "Rename only the first CSV header column from route to route_id, preserving row values and the zone column. Also inspect the existing zone-filtering CLI test to identify a follow-up test location. Do not change the tests.",
        refs,"mixed-implementation-retrieval")
    code.append(base.state(base.archive(c,x),x,"pair",parts=("route-csv-header","route-zone-test-read")))
    return code


def main():
    base.isolate()
    atoms,pairs,_=base.define_fixtures()
    initial=load(OUT/"screen.json")
    shadow=load(OUT/"shell-recheck.json")
    wins={r["id"]:r["wins"] for r in initial}
    for row in shadow:
        wins[row["id"]]+=bool(row["complete"] and not row["native"])
    n={r["id"]:r["draws"] for r in initial}
    selected=[s for s in combos(atoms,pairs)
              if all(wins[p]/n[p]>=.75 for p in s[0]["parts"])]
    selected,failed=base.preflight(selected)
    if not selected:
        print("No selected pairs passed audit",failed,flush=True)
        return
    if (OUT/"follow-up-session.json").exists():
        raise RuntimeError("Follow-up already started")
    svc=tinker.ServiceClient(display_name="inkling-mini-atomic-composition-follow-up")
    dump(OUT/"follow-up-session.json",{"id":svc.holder.get_session_id()})
    sampler=svc.create_sampling_client(base_model=base.runner.MODEL).result(timeout=80)
    base.runner.inspect_sample=base.atomic_grade
    events=base.runner.monitor()
    sidx={s[0]["id"]:s for s in selected}
    outcomes=[]
    timing=[]
    wider=[]
    for phase,reps,seed in (("follow-up-4",selected,11200),("follow-up-8",wider,11300)):
        if not reps:
            continue
        emitted,summary=base.observe(phase,sampler,reps,4,seed,events)
        outcomes.extend(emitted)
        timing.append(summary)
        merged={}
        for row in emitted:
            scored=one(sidx[row["id"]],row)
            if scored is not None:
                shadow.append({"id":row["id"],"phase":phase,"file":f"{row['id']}-{row['replicate']:02}.json.gz",
                               "native":row["binary"],**scored})
            merged[row["id"]]=merged.get(row["id"],0)+int(bool(row["binary"] or scored and scored["complete"]))
        if phase=="follow-up-4":
            wider.extend(s for s in selected if 0<merged.get(s[0]["id"],0)<4)
    added=base.aggregate(selected,outcomes)
    for row in added:
        row["atoms_ready"]=True
        row["readiness_basis"]="native or executable Bash pass"
    dump(OUT/"screen.json",initial+added)
    dump(OUT/"shell-recheck.json",shadow)
    result=load(OUT/"outcome.json")
    result["requests"]+=len(outcomes)
    result["phases"]+=timing
    result["follow_up"]={"states":[s[0]["id"] for s in selected],"failed_audit":failed}
    dump(OUT/"outcome.json",result)
    try:
        base.runner.store_billing(svc)
        source=OUT/"billing.json"
        target=OUT/"follow-up-billing.json"
        if source.exists():
            target.write_bytes(source.read_bytes())
    except Exception as error:
        print("Follow-up billing",type(error).__name__,flush=True)

if __name__=="__main__":
    main()
