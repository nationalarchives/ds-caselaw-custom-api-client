xquery version "1.0-ml";

import module namespace filters = "https://caselaw.nationalarchives.gov.uk/search/filters" at "/judgments/search/filters.xqy";

declare function local:band-statistics($reference, $options, $query, $count) {
    map:map()
        => map:with("count", $count)
        => map:with("mean", if ($count = 0) then null-node {} else cts:avg-aggregate($reference, $options, $query))
        => map:with("median", if ($count = 0) then null-node {} else cts:median(cts:values($reference, (), $options, $query)))
        => map:with("minimum", if ($count = 0) then null-node {} else cts:min($reference, $options, $query))
        => map:with("maximum", if ($count = 0) then null-node {} else cts:max($reference, $options, $query))
        => map:with("standard_deviation", if ($count = 0) then null-node {} else cts:stddev-p($reference, $options, $query))
};

declare variable $metric as xs:string external;
declare variable $date_property as xs:string external;
declare variable $buckets as xs:string external;
declare variable $search_parameters as xs:string external;

let $document-query := filters:build-search-query(xdmp:from-json-string($search_parameters))
let $publication-count := $metric = "first_publication_count"
let $reference := if ($publication-count)
    then cts:element-reference(fn:QName("", $date_property), "type=dateTime")
    else cts:element-reference(fn:QName("", $metric), "type=long")
let $date-name := fn:QName("", $date_property)
let $options := ("properties", "fragment-frequency")
let $is-duration := $metric = ("tdr_to_first_publish", "tdr_to_latest_publish")
let $result := map:map()
let $_ :=
    for $bucket in json:array-values(xdmp:from-json-string($buckets))
    let $query := cts:and-query((
        cts:document-fragment-query($document-query),
        cts:element-range-query($date-name, ">=", xs:dateTime(map:get($bucket, "start"))),
        cts:element-range-query($date-name, "<", xs:dateTime(map:get($bucket, "end"))),
        (: 1970-01-01 is the unknown-publication-date sentinel. :)
        cts:not-query(cts:element-range-query($date-name, "=", xs:dateTime("1970-01-01T00:00:00Z")))
    ))
    let $count := cts:count-aggregate($reference, $options, $query)
    return if ($publication-count) then
        map:put($result, map:get($bucket, "label"), map:map() => map:with("count", $count))
    else
    let $over-query := cts:and-query((
        $query,
        cts:element-range-query(fn:QName("", $metric), ">", xs:long(86400))
    ))
    let $under-one-hour-query := cts:and-query((
        $query,
        cts:element-range-query(fn:QName("", $metric), "<", xs:long(3600))
    ))
    let $within-half-day-query := cts:and-query((
        $query,
        cts:element-range-query(fn:QName("", $metric), ">=", xs:long(3600)),
        cts:element-range-query(fn:QName("", $metric), "<=", xs:long(12600))
    ))
    let $same-day-query := cts:and-query((
        $query,
        cts:element-range-query(fn:QName("", $metric), ">", xs:long(12600)),
        cts:element-range-query(fn:QName("", $metric), "<=", xs:long(43200))
    ))
    let $next-day-query := cts:and-query((
        $query,
        cts:element-range-query(fn:QName("", $metric), ">", xs:long(43200)),
        cts:element-range-query(fn:QName("", $metric), "<=", xs:long(86400))
    ))
    let $within-24-hours-query := cts:and-query((
        $query,
        cts:element-range-query(fn:QName("", $metric), "<=", xs:long(86400))
    ))
    let $over-count := if ($is-duration and $count > 0)
        then cts:count-aggregate($reference, $options, $over-query) else 0
    let $under-one-hour-count := if ($is-duration and $count > 0)
        then cts:count-aggregate($reference, $options, $under-one-hour-query) else 0
    let $within-half-day-count := if ($is-duration and $count > 0)
        then cts:count-aggregate($reference, $options, $within-half-day-query) else 0
    let $same-day-count := if ($is-duration and $count > 0)
        then cts:count-aggregate($reference, $options, $same-day-query) else 0
    let $next-day-count := if ($is-duration and $count > 0)
        then cts:count-aggregate($reference, $options, $next-day-query) else 0
    let $within-24-hours-count := $count - $over-count
    let $journey-time-bands := if ($is-duration) then
        map:map()
            => map:with("under_one_hour", local:band-statistics($reference, $options, $under-one-hour-query, $under-one-hour-count))
            => map:with("within_half_day", local:band-statistics($reference, $options, $within-half-day-query, $within-half-day-count))
            => map:with("same_day", local:band-statistics($reference, $options, $same-day-query, $same-day-count))
            => map:with("next_day", local:band-statistics($reference, $options, $next-day-query, $next-day-count))
            => map:with("over_24_hours", local:band-statistics($reference, $options, $over-query, $over-count))
            => map:with("within_24_hours", local:band-statistics($reference, $options, $within-24-hours-query, $within-24-hours-count))
        else null-node {}
    let $statistics := map:map()
        => map:with("count", $count)
        => map:with("sum", if ($count = 0) then 0 else cts:sum-aggregate($reference, $options, $query))
        => map:with("mean", if ($count = 0) then null-node {} else cts:avg-aggregate($reference, $options, $query))
        => map:with("median", if ($count = 0) then null-node {} else cts:median(cts:values($reference, (), $options, $query)))
        => map:with("under_one_hour_count", if ($is-duration) then $under-one-hour-count else null-node {})
        => map:with("within_half_day_count", if ($is-duration) then $within-half-day-count else null-node {})
        => map:with("same_day_count", if ($is-duration) then $same-day-count else null-node {})
        => map:with("next_day_count", if ($is-duration) then $next-day-count else null-node {})
        => map:with("journey_time_bands", $journey-time-bands)
        => map:with("within_24_hours_count", if ($is-duration) then $within-24-hours-count else null-node {})
        => map:with("over_24_hours_count", if ($is-duration) then $over-count else null-node {})
        => map:with("over_24_hours_mean", if ($over-count = 0) then null-node {} else cts:avg-aggregate($reference, $options, $over-query))
        => map:with("over_24_hours_median", if ($over-count = 0) then null-node {} else cts:median(cts:values($reference, (), $options, $over-query)))
        => map:with("over_24_hours_minimum", if ($over-count = 0) then null-node {} else cts:min($reference, $options, $over-query))
        => map:with("over_24_hours_maximum", if ($over-count = 0) then null-node {} else cts:max($reference, $options, $over-query))
        => map:with("over_24_hours_standard_deviation", if ($over-count = 0) then null-node {} else cts:stddev-p($reference, $options, $over-query))
        => map:with("minimum", if ($count = 0) then null-node {} else cts:min($reference, $options, $query))
        => map:with("maximum", if ($count = 0) then null-node {} else cts:max($reference, $options, $query))
        => map:with("standard_deviation", if ($count = 0) then null-node {} else cts:stddev-p($reference, $options, $query))
    return map:put($result, map:get($bucket, "label"), $statistics)
return xdmp:to-json-string($result)
