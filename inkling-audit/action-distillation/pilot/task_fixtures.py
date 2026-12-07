"""Original, text-only repositories for the data-construction pilot."""

def rd(path): return {"name":"read","args":{"filePath":"/app/"+path}}
def edit(path,old,new): return {"name":"edit","args":{"filePath":"/app/"+path,"oldString":old,"newString":new}}
def cmd(command): return {"name":"bash","args":{"command":command,"workdir":"/app"}}
def task(name,domain,split,request,files,points,checks=()):
    return dict(name=name,domain=domain,split=split,request=request,files=files,points=points,checks=checks)
def point(kind,must_see,actions,dependencies=()):
    return dict(kind=kind,must_see=must_see,reference=actions,dependencies=dependencies)

TASKS=[
task("quay-handoff","logistics","train",
     "Summarize the berth cut-off from docs/cutoff.md, the overflow trigger in config/queue.txt, and the late-arrival wording in tests/arrival.txt. Cite each file.",
     {"docs/cutoff.md":"Berth cut-off: 16:20 local. The gate closes at 17:00.\n",
      "config/queue.txt":"overflow_trigger=14 awaiting permits\nretry_interval=8 minutes\n",
      "tests/arrival.txt":"late_arrival_alert=Please wait at the east shelter.\n"},
     [point("homogeneous",[],[rd("docs/cutoff.md"),rd("config/queue.txt"),rd("tests/arrival.txt")])]),
task("loom-patch","text-processing","train",
     "In src/defaults.py change WRAP_WIDTH = 68 to WRAP_WIDTH = 76. Separately check docs/tabs.md and report the documented number of spaces per tab.",
     {"src/defaults.py":"WRAP_WIDTH = 68\nHARD_LIMIT = 100\n","docs/tabs.md":"Exported tabs use four spaces.\n"},
     [point("heterogeneous",[],[edit("src/defaults.py","WRAP_WIDTH = 68","WRAP_WIDTH = 76"),rd("docs/tabs.md")])],
     [("src/defaults.py","WRAP_WIDTH = 76")]),
task("marsh-units","sensor-config","train",
     "Switch the humidity setting from a fraction to percent in all three named places. In src/units.py change UNIT = 'fraction' to UNIT = 'percent' and SCALE = 1 to SCALE = 100. In defaults.toml replace unit = 'fraction' with unit = 'percent'. In docs/reading.md replace 'Humidity is shown as a fraction.' with 'Humidity is shown as a percent.'. Keep these files consistent.",
     {"src/units.py":"UNIT = 'fraction'\nSCALE = 1\n","defaults.toml":"unit = 'fraction'\n","docs/reading.md":"Humidity is shown as a fraction.\n"},
     [point("coherent_edits",[],[edit("src/units.py","UNIT = 'fraction'\nSCALE = 1","UNIT = 'percent'\nSCALE = 100"),
                                edit("defaults.toml","unit = 'fraction'","unit = 'percent'"),
                                edit("docs/reading.md","Humidity is shown as a fraction.","Humidity is shown as a percent.")])],
     [("src/units.py","SCALE = 100"),("defaults.toml","unit = 'percent'"),("docs/reading.md","shown as a percent.")]),
task("tile-inventory","asset-catalog","train",
     "Normalize incoming.json into catalog.json using the taskops normalize command, then verify catalog.json using taskops validate. Keep incoming.json unchanged.",
     {"incoming.json":'[{"id": "m17", "count": 2},{"id": "a08", "count": 11}]\n'},
     [point("ordered",[],[cmd("taskops normalize incoming.json catalog.json && taskops validate catalog.json")],
            ["validate reads the successful normalize output; use &&."])]),
task("reading-room","room-booking","train",
     "Start with registry.txt. It names the file used by the current rotation. Read that file, determine from its human-readable policy whether an unaccompanied visitor may use the quiet desk, and quote the relevant rule. Do not inspect inactive policies.",
     {"registry.txt":"current policy = policies/evening.txt\n",
      "policies/morning.txt":"Visitors may use the quiet desk on their own.\n",
      "policies/evening.txt":"Visitors may use the quiet desk only with their host present.\n"},
     [point("adaptive",[],[rd("registry.txt")],["The policy path is unknown before the registry result."]),
      point("adaptive",["registry.txt"],[rd("policies/evening.txt")],["Use the named active file only."])]),
task("frost-audit","warehouse-reports","validation",
     "Report the max bin count from config/warehouse.txt, the accepted export encoding from docs/export.md, and the invalid bin sentinel from tests/bin_contract.txt. Ground the answer in those files.",
     {"config/warehouse.txt":"max_bins=32\n","docs/export.md":"Export encoding: UTF-8.\n","tests/bin_contract.txt":"invalid bin sentinel: -9\n"},
     [point("homogeneous",[],[rd("config/warehouse.txt"),rd("docs/export.md"),rd("tests/bin_contract.txt")])]),
task("orchard-label","field-forms","validation",
     "Replace STAMP = 'draft' with STAMP = 'checked' in src/stamp.py. Independently find the documented pruning season in docs/timing.md. Report the season when finished.",
     {"src/stamp.py":"STAMP = 'draft'\n","docs/timing.md":"Pruning season: late winter.\n"},
     [point("heterogeneous",[],[edit("src/stamp.py","STAMP = 'draft'","STAMP = 'checked'"),rd("docs/timing.md")])],
     [("src/stamp.py","STAMP = 'checked'")]),
task("beacon-ledger","metering","validation",
     "Create indexed.json from ledger.json with taskops normalize, then run taskops validate on indexed.json. Do not change the input.",
     {"ledger.json":'[{"id":"z", "count":0},{"id":"b", "count":3}]\n'},
     [point("ordered",[],[cmd("taskops normalize ledger.json indexed.json && taskops validate indexed.json")],
            ["Check indexed.json only after its producer succeeds."])]),
]

EXTRA=task("kiln-rotation","kiln-operations","train",
     "Start by using read on src/schedule.py. Change SETPOINT = 73 to SETPOINT = 81 there. Independently report where staff leave the release log. The source names the policy file, which should remain unchanged.",
     {"src/schedule.py":"SETPOINT = 73\nLOG_POLICY = 'docs/release-log.md'\n",
      "docs/release-log.md":"Staff leave the release log in the red binder on shelf C.\n"},
     [point("heterogeneous",["src/schedule.py"],[edit("src/schedule.py","SETPOINT = 73","SETPOINT = 81"),rd("docs/release-log.md")],
            ["The declared edit tool requires a prior read. The unrelated policy can be read alongside the edit."])],
     [("src/schedule.py","SETPOINT = 81")])
