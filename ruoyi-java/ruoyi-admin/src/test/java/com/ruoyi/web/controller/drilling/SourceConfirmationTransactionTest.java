package com.ruoyi.web.controller.drilling;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.annotation.*;
import java.util.Map;
import static org.junit.jupiter.api.Assertions.*;
/** A nested commit cannot override its outer review transaction's isolation. */
class SourceConfirmationTransactionTest {
 @Test void sourceReviewUsesTheSameCommittedReadsAsDirectPublication() throws Exception {
  for(String name:new String[]{"confirmReview","commit"}){
   var method=SourceRegistryController.class.getMethod(name,Long.class,Long.class,Map.class);
   assertEquals(Isolation.READ_COMMITTED,method.getAnnotation(Transactional.class).isolation(),name);
  }
 }
}
