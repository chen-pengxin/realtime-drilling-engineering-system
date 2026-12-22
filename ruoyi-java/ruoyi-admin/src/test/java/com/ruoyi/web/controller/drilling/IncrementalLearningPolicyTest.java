package com.ruoyi.web.controller.drilling;

import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class IncrementalLearningPolicyTest {
    @Test void defaultThresholdIsTenThousandAndIndependentOfTrainingWindow() {
        Map<String, Object> policy = IncrementalLearningService.defaults();
        assertEquals("10000", policy.get("minimumNewSamples"));
        assertEquals(256, policy.get("windowSize"));
        assertDoesNotThrow(() -> IncrementalLearningService.validate(policy));
    }

    @Test void thresholdRemainsConfigurableWithinSupportedRange() {
        Map<String, Object> policy = IncrementalLearningService.defaults();
        policy.put("minimumNewSamples", 75);
        assertDoesNotThrow(() -> IncrementalLearningService.validate(policy));
        policy.put("minimumNewSamples", "123456789012345678901234567890");
        assertDoesNotThrow(() -> IncrementalLearningService.validate(policy));
    }

    @Test void legacyBuiltInDefaultMigratesWithoutOverwritingCustomThresholds() {
        Map<String, Object> legacy = DrillingAlgorithmDefaults.merged(Map.of(
                "prediction", Map.of("modelSource", "ATTITUDE_V1", "minimumNewSamples", 10)));
        Map<?, ?> prediction = (Map<?, ?>) legacy.get("prediction");
        assertEquals(10000, prediction.get("minimumNewSamples"));
        assertEquals(2, prediction.get("sampleThresholdPolicyVersion"));

        Map<String, Object> configured = DrillingAlgorithmDefaults.merged(Map.of(
                "prediction", Map.of("modelSource", "ATTITUDE_V1", "minimumNewSamples", 75)));
        assertEquals(75, ((Map<?, ?>) configured.get("prediction")).get("minimumNewSamples"));

        Map<String, Object> explicitlyConfigured = DrillingAlgorithmDefaults.merged(Map.of(
                "prediction", Map.of("modelSource", "ATTITUDE_V1", "minimumNewSamples", 10,
                        "sampleThresholdPolicyVersion", 2)));
        assertEquals(10, ((Map<?, ?>) explicitlyConfigured.get("prediction")).get("minimumNewSamples"));
    }

    @Test void engineeringConfigAcceptsConfiguredThresholdAndRejectsOutOfRangeValues() {
        Map<String, Object> defaults = DrillingAlgorithmDefaults.create();
        assertDoesNotThrow(() -> EngineeringConfigController.validateAlgorithmDefaults(defaults));
        @SuppressWarnings("unchecked") Map<String, Object> prediction = (Map<String, Object>) defaults.get("prediction");
        prediction.put("minimumNewSamples", 1);
        assertThrows(IllegalArgumentException.class, () -> EngineeringConfigController.validateAlgorithmDefaults(defaults));
        prediction.put("minimumNewSamples", 10001);
        assertDoesNotThrow(() -> EngineeringConfigController.validateAlgorithmDefaults(defaults));
        prediction.put("minimumNewSamples", "123456789012345678901234567890");
        assertDoesNotThrow(() -> EngineeringConfigController.validateAlgorithmDefaults(defaults));
        prediction.put("minimumNewSamples", "1.5");
        assertThrows(IllegalArgumentException.class, () -> EngineeringConfigController.validateAlgorithmDefaults(defaults));
    }

    @Test void alarmToneMustMatchOneOfTheSupportedBrowserPatterns() {
        Map<String, Object> defaults = DrillingAlgorithmDefaults.create();
        @SuppressWarnings("unchecked") Map<String, Object> prediction = (Map<String, Object>) defaults.get("prediction");
        for (String tone : java.util.List.of("TRIPLE", "DOUBLE", "LOW")) {
            prediction.put("alarmTone", tone);
            assertDoesNotThrow(() -> EngineeringConfigController.validateAlgorithmDefaults(defaults));
        }
        prediction.put("alarmTone", "SILENT");
        assertThrows(IllegalArgumentException.class, () -> EngineeringConfigController.validateAlgorithmDefaults(defaults));
    }
    @Test void customSourcesShareTriggerSettingsWithoutReplacingSourceBindings(){
        var first=Map.<String,Object>of("wellboreId",10L,"minimumNewSamples","2000","autoActivate",true);
        var second=Map.<String,Object>of("wellboreId",20L,"minimumNewSamples","4000");
        var global=Map.<String,Object>of("prediction",Map.of("modelSource","CUSTOM","autoIncrementalTraining",true,
            "minimumNewSamples","7541","trainingIntervalSeconds",600,"autoActivate",false,"trainOnRevision",false));
        var policy1=IncrementalLearningService.globalTrainingPolicy(first,global);
        var policy2=IncrementalLearningService.globalTrainingPolicy(second,global);
        assertEquals(10L,policy1.get("wellboreId"));assertEquals(20L,policy2.get("wellboreId"));
        assertEquals("7541",policy1.get("minimumNewSamples"));assertEquals("7541",policy2.get("minimumNewSamples"));
        assertEquals(600,policy1.get("intervalSeconds"));assertEquals(false,policy1.get("autoActivate"));
        assertEquals(false,policy1.get("trainOnRevision"));
        assertFalse(IncrementalLearningService.automaticTrainingEnabled(Map.of("prediction",Map.of("modelSource","ATTITUDE_V1","autoIncrementalTraining",true))));
    }
}
