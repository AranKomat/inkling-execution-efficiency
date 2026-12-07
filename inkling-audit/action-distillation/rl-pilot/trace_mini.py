"""Extract aggregate server timing from the private Mini Perfetto trace."""
import json
from pathlib import Path

from perfetto.trace_processor import TraceProcessor

HERE=Path(__file__).resolve().parent/"mini-results"

def main():
    with TraceProcessor(trace=str(HERE/"session.pftrace")) as tp:
        def query(sql):
            return [dict((k,v) for k,v in vars(r).items()) for r in tp.query(sql)]
        tracks=query("""
            select t.name as name, count(*) as points,
                   min(c.value) as minimum, max(c.value) as maximum,
                   sum(case when c.value > 0 then 1 else 0 end) as positive_points
            from counter c join counter_track t on c.track_id=t.id
            where lower(t.name) like '%rate%limit%'
                or lower(t.name) like '%queue%'
                or lower(t.name) like '%wait%'
                or lower(t.name) like '%flight%'
                or lower(t.name) like '%utilization%'
            group by t.name order by t.name
        """)
        scopes=query("""
            select case
                       when lower(name) like '%rate%limit%' then 'rate limit'
                       when lower(name) like '%waiting%' or lower(name) like '%queue%' then 'queue or wait'
                       when name = 'SaveWeightsForSamplerRequest' then 'sampler refresh'
                       when name like 'sample % [IN-FLIGHT]' then 'sample in-flight marker'
                       when name like 'sample %' then 'completed sample span'
                       when lower(name) like '%optim%' then 'optimizer'
                       when name = 'FwdBwdRequest' then 'forward/backward'
                       else 'other'
                   end as kind, count(*) as events,
                   avg(case when dur>=0 then dur end)/1e9 as mean_seconds,
                   max(case when dur>=0 then dur end)/1e9 as max_seconds
            from slice group by kind order by kind
        """)
        queue_keys=query("""
          select distinct key from args
          where lower(key) like '%queue%' or lower(key) like '%wait%' or lower(key) like '%limit%'
          order by key
        """)
        trace=dict(tracks=tracks,span_kinds=scopes,queue_arg_keys=[x["key"] for x in queue_keys])
        (HERE/"trace-summary.json").write_text(json.dumps(trace,indent=2)+"\n")
        print(json.dumps(trace,indent=2))

if __name__=="__main__":
    main()
