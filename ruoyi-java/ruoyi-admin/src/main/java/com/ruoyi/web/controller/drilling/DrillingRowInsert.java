package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
/** Bound packet sizes while keeping every row in the caller's transaction. */
final class DrillingRowInsert {
 private DrillingRowInsert(){}
 static void insert(JdbcTemplate db,String prefix,List<Object[]> rows,String suffix){
  if(rows.isEmpty())return;
  int width=rows.get(0).length;
  if(width==0||rows.stream().anyMatch(row->row.length!=width))throw new IllegalArgumentException("批量数据列数不一致");
  String place="("+String.join(",",Collections.nCopies(width,"?"))+")";
  for(int start=0;start<rows.size();start+=200){
   int end=Math.min(start+200,rows.size());var args=new ArrayList<Object>((end-start)*width);
   for(int i=start;i<end;i++)Collections.addAll(args,rows.get(i));
   db.update(prefix+String.join(",",Collections.nCopies(end-start,place))+suffix,args.toArray());
  }
 }
}
