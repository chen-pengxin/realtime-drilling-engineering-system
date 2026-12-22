package com.ruoyi.web.controller.drilling;

import java.util.*;
import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.serializer.SerializerFeature;

/** Complete, independent engineering defaults for each replanning scene. */
final class ReplanningScenarios {
    static final List<String> SCENES=List.of("DEVIATION","COLLISION");
    static String canonicalScene(String value){return switch(value){case "BUILD","DROP","TURN","HOLD"->"DEVIATION";case "OBSTACLE"->"COLLISION";default->value;};}
    private ReplanningScenarios() {}
    @SuppressWarnings("unchecked")
    static Map<String,Object> copy(Map<?,?> value){return JSON.parseObject(JSON.toJSONString(value,SerializerFeature.WriteMapNullValue),Map.class);}
    @SuppressWarnings("unchecked")
    static void normalize(Map<String,Object> planning, Object stored) {
        var base=copy(planning);base.remove("scenarios");
        base.putIfAbsent("slidingCurvatureDegPer30m",10.0);
        base.putIfAbsent("compositeCurvatureDegPer30m",1.0);
        var standardOptions=base.get("nativeOptions") instanceof Map<?,?> raw?copy(raw):new LinkedHashMap<String,Object>();
        standardOptions.putIfAbsent("target_position_method","COORDINATE_CLOSURE");
        standardOptions.putIfAbsent("target_plane_inclination_deg",0.);
        standardOptions.putIfAbsent("target_plane_azimuth_deg",0.);
        standardOptions.putIfAbsent("target_deviation_limits_m",List.of(.5,.5,.001));
        standardOptions.putIfAbsent("bypass_layout_selection","MANUAL");
        standardOptions.putIfAbsent("collision_scene_method","PREDICTED_INTERVAL_RISK");
        standardOptions.putIfAbsent("obstacle_cylinders",List.of());
        base.put("nativeOptions",standardOptions);
        var existing=new LinkedHashMap<String,Object>();if(stored instanceof Map<?,?> map)map.forEach((k,v)->existing.put(String.valueOf(k),v));
        if(!existing.containsKey("DEVIATION")&&existing.containsKey("BUILD"))existing.put("DEVIATION",existing.get("BUILD"));
        if(!existing.containsKey("COLLISION")&&existing.containsKey("OBSTACLE"))existing.put("COLLISION",existing.get("OBSTACLE"));
        var result=new LinkedHashMap<String,Object>();
        for(String scene:SCENES){
            var p=copy(base);
            if(existing.get(scene) instanceof Map<?,?> item){
                var options=p.get("nativeOptions") instanceof Map<?,?> original?copy(original):new LinkedHashMap<String,Object>();
                merge(p,copy(item));
                if(item.get("nativeOptions") instanceof Map<?,?> overrides)merge(options,overrides);
                p.put("nativeOptions",options);
            }
            p.putIfAbsent("neighborMode","SELECTED");
            p.putIfAbsent("constraintMode","GLOBAL");
            var target=p.get("target") instanceof Map<?,?> targetMap?targetMap:Map.of();
            var attitude=new LinkedHashMap<String,Object>(Map.of("constrainAttitude",target.get("inclination")!=null||target.get("azimuth")!=null,"inclinationToleranceDeg",.5,"azimuthToleranceDeg",.5));
            if(p.get("targetConstraints") instanceof Map<?,?> savedAttitude)attitude.putAll(copy(savedAttitude));
            p.put("targetConstraints",attitude);
            if(!existing.containsKey(scene)&&scene.equals("COLLISION")){
                p.put("maxDoglegDegPer30m",10.0);
                if(p.get("segmentBounds") instanceof List<?> bounds){
                    String mode=String.valueOf(((Map<?,?>)p.get("nativeOptions")).getOrDefault("trajectory_mode",null));
                    for(int i=0;i<bounds.size();i++)if(bounds.get(i) instanceof Map<?,?> raw){
                        var row=(Map<String,Object>)raw;
                        boolean straight=!"arc".equals(mode)&&((i%2==0)=="straight-arc".equals(mode));
                        row.put("maxDls",straight?0.:10.);
                        if(row.get("dls_deg_per_30m") instanceof List<?> pair)row.put("dls_deg_per_30m",List.of(straight?0.:pair.get(0),straight?0.:10.));
                    }
                }
            }
            if(!(existing.get(scene) instanceof Map<?,?> saved)||!saved.containsKey("maxInclinationRateDegPer30m"))p.put("maxInclinationRateDegPer30m",scene.equals("COLLISION")?8.0:6.0);
            if(!(existing.get(scene) instanceof Map<?,?> saved)||!saved.containsKey("maxAzimuthRateDegPer30m"))p.put("maxAzimuthRateDegPer30m",scene.equals("COLLISION")?8.0:6.0);
            p.putIfAbsent("minInclinationRateDegPer30m",null);
            p.putIfAbsent("minAzimuthRateDegPer30m",null);
            result.put(scene,p);
        }
        planning.put("scenarios",result);
    }
    @SuppressWarnings("unchecked")
    static void merge(Map<String,Object> target,Map<?,?> overrides){
        overrides.forEach((key,value)->{
            String k=String.valueOf(key);
            if(value instanceof Map<?,?> map&&target.get(k) instanceof Map<?,?> current)merge((Map<String,Object>)current,map);
            else target.put(k,value);
        });
    }
    /** Use the stored target region only when it matches this task target. */
    static Map<String,Object> targetZone(org.springframework.jdbc.core.JdbcTemplate db,Map<String,Object> payload){
        if(!(payload.get("target") instanceof Map<?,?> point))return Map.of();
        Long selected=SourceRegistryController.id(payload.get("target_id"));
        String sql="SELECT target_id,target_name,target_type,geometry_json,tolerance_json FROM drilling_target WHERE well_group_id=? AND well_id=? AND status='ACTIVE'";
        var rows=selected==null?db.queryForList(sql,payload.get("well_group_id"),payload.get("well_id")):
                db.queryForList(sql+" AND target_id=?",payload.get("well_group_id"),payload.get("well_id"),selected);
        if(selected!=null&&rows.isEmpty())throw new IllegalArgumentException("靶区已停用或不属于当前井，请重新选择目标");
        Map<String,Object> matched=Map.of();
        for(var row:rows){
            var geometry=SourceRegistryController.obj(row.get("geometry_json"));
            try{
                if(Math.sqrt(Math.pow(number(geometry,"north")-number(point,"north"),2)+Math.pow(number(geometry,"east")-number(point,"east"),2)+Math.pow(number(geometry,"tvd")-number(point,"tvd"),2))>.01)continue;
                var zone=TargetRegions.zone(row.get("target_type"),geometry,SourceRegistryController.obj(row.get("tolerance_json")));
                if(zone.isEmpty())continue;
                if(!matched.isEmpty())return Map.of(); // No implicit choice between colocated regions.
                if(row.get("target_id")!=null)zone.put("target_id",row.get("target_id"));
                if(row.get("target_name")!=null)zone.put("target_name",row.get("target_name"));
                matched=zone;
            }catch(IllegalArgumentException|NullPointerException ignored){ /* No unverified region is invented. */ }
        }
        return matched;
    }
    static void validateProfiles(Map<?,?> planning){
        if(planning.get("surfaceDefaults") instanceof Map<?,?> surface){
            if(number(surface,"initialVerticalMinimumM")<=0||number(surface,"maxSegmentLengthM")<number(surface,"initialVerticalMinimumM"))throw new IllegalArgumentException("井口默认段长范围不正确");
            if(!List.of("arc","arc-straight","straight-arc").contains(surface.get("trajectoryMode")))throw new IllegalArgumentException("井口默认段型不正确");
            if(!List.of(3,4,5).contains(((Number)surface.get("segmentCount")).intValue()))throw new IllegalArgumentException("井口默认段数须为3、4或5");
            for(String key:List.of("roundTargetLastSegment","boxFirstTargetLastSegment"))if(!List.of("straight","arc").contains(surface.get(key)))throw new IllegalArgumentException("靶点默认接入段型不正确");
        }
        if(!(planning.get("scenarios") instanceof Map<?,?> stored))return;
        for(Object key:stored.keySet())if(!SCENES.contains(canonicalScene(String.valueOf(key)))&&!"TREND".equals(String.valueOf(key)))throw new IllegalArgumentException("未知再规划场景："+key);
        var normalized=copy(planning);normalize(normalized,stored);
        for(String scene:SCENES){
            var p=select(normalized,scene);
            try{
                validateRateBounds(p,"DegPer30m");
                double lo=number(p,"minSegmentLength"),hi=number(p,"maxSegmentLength");
                if(lo<=0||hi<lo)throw new IllegalArgumentException("段长上下限不正确");
                validateDrillingResponse(p);
                lo=number(p,"minDoglegDegPer30m");hi=number(p,"maxDoglegDegPer30m");
                if(lo<0||hi<=0||hi<lo)throw new IllegalArgumentException("曲率上下限不正确");
                for(String key:List.of("minimumSf","targetToleranceM"))if(number(p,key)<=0)throw new IllegalArgumentException(key+"必须大于0");
                for(String key:List.of("maxIterations","realtimeBudgetSeconds")){double n=number(p,key);if(n<1||n!=Math.rint(n)||key.equals("maxIterations")&&n>5000)throw new IllegalArgumentException("迭代次数或等待时间不正确");}
                if(!List.of("SELECTED","ALL_ASSOCIATED").contains(p.get("neighborMode")))throw new IllegalArgumentException("邻井范围不正确");
                if(!List.of("SLSQP","ALL","trust-constr","COBYLA","COBYQA","SLSQP_ECI","SLSQP_D2ECI").contains(p.get("solver")))throw new IllegalArgumentException("求解器不正确");
                if(!List.of("GLOBAL","PER_SEGMENT").contains(p.get("constraintMode")))throw new IllegalArgumentException("约束方式不正确");
                var options=(Map<?,?>)p.get("nativeOptions");
                if(!List.of("MANUAL","D2").contains(options.get("bypass_layout_selection")))throw new IllegalArgumentException("绕障段型选择方法不正确");
                if(!List.of("COORDINATE_CLOSURE","TARGET_PLANE_DEVIATIONS").contains(options.get("target_position_method")))throw new IllegalArgumentException("中靶位置约束方法不正确");
                if(!List.of("PREDICTED_INTERVAL_RISK","SYT_5435_9_3_4").contains(options.get("collision_scene_method")))throw new IllegalArgumentException("绕障判别方法不正确");
                double normal=number(options,"target_plane_inclination_deg");if(normal<0||normal>180)throw new IllegalArgumentException("靶面法线井斜须为0～180°");
                number(options,"target_plane_azimuth_deg");
                if(!(options.get("target_deviation_limits_m") instanceof List<?> limits)||limits.size()!=3||limits.stream().anyMatch(v->!(v instanceof Number)||!Double.isFinite(((Number)v).doubleValue())||((Number)v).doubleValue()<=0))throw new IllegalArgumentException("中靶偏差限值不正确");
                double count=number(options,"n_segments");
                if(count<1||count>5||count!=Math.rint(count)||number(options,"centerline_min_distance_m")<=0)throw new IllegalArgumentException("段数或中心距不正确");
                if(!List.of("arc","arc-straight","straight-arc").contains(options.get("trajectory_mode")))throw new IllegalArgumentException("轨迹段组合不正确");
                if("PER_SEGMENT".equals(p.get("constraintMode")))AutomationInputs.planningBounds(p).forEach(row->{
                    for(String key:List.of("length_m","dls_deg_per_30m")){
                        var pair=(List<?>)row.get(key);double a=Double.parseDouble(String.valueOf(pair.get(0))),b=Double.parseDouble(String.valueOf(pair.get(1)));
                        if(!Double.isFinite(a)||!Double.isFinite(b)||a>b||a<0||key.equals("length_m")&&a==0)throw new IllegalArgumentException("分段上下限不正确");
                    }
                });
                if(p.get("target") instanceof Map<?,?> target)for(String axis:List.of("north","east","tvd"))number(target,axis);
                var attitude=(Map<?,?>)p.get("targetConstraints");
                if(number(attitude,"inclinationToleranceDeg")<=0||number(attitude,"azimuthToleranceDeg")<=0)throw new IllegalArgumentException("终端姿态容差必须大于0");
            }catch(RuntimeException ex){throw new IllegalArgumentException(scene+"场景配置错误："+ex.getMessage(),ex);}
        }
    }
    static void validateRateBounds(Map<?,?> values,String suffix){
        for(String angle:List.of("Inclination","Azimuth")){
            String label=angle.equals("Inclination")?"井斜角变化率":"方位角变化率";
            String min="min"+angle+"Rate"+suffix,max="max"+angle+"Rate"+suffix;
            Double lower=values.get(min)==null?null:number(values,min);
            Double upper=values.get(max)==null?null:number(values,max);
            if(lower!=null&&lower<0)throw new IllegalArgumentException(label+"下限不能为负数");
            if(upper!=null&&upper<=0)throw new IllegalArgumentException(label+"上限必须大于0");
            if(lower!=null&&upper!=null&&lower>upper)throw new IllegalArgumentException(label+"下限不能大于上限");
        }
    }
    static void validateDrillingResponse(Map<?,?> planning){
        for(String key:List.of("slidingCurvatureDegPer30m","compositeCurvatureDegPer30m")){
            double value=!planning.containsKey(key)?(key.startsWith("sliding")?6.0:0.0):number(planning,key);
            if(value<0)throw new IllegalArgumentException("K滑动和K复合必须为非负有限数，单位为°/30m");
        }
    }
    private static double number(Map<?,?> map,String key){
        double value=Double.parseDouble(String.valueOf(map.get(key)));
        if(!Double.isFinite(value))throw new IllegalArgumentException(key+"必须是有限数字");return value;
    }
    static Map<String,Object> select(Map<?,?> planning,String scene){
        scene=canonicalScene(scene);
        if(!SCENES.contains(scene))throw new IllegalArgumentException("未知再规划场景");
        var profiles=(Map<?,?>)planning.get("scenarios");return copy((Map<?,?>)profiles.get(scene));
    }
}
