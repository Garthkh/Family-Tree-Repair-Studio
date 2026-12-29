import java.io.File;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import com.healthmarketscience.jackcess.*;
class LegacyCreate {
  static void check(boolean b,String msg)throws Exception {if(!b)throw new Exception(msg);}
  static int num(Object o){return o==null?0:((Number)o).intValue();}
  static Map<String,Object> blank(Table t,String key,int value)throws Exception{
    check(t.getRowCount()==1,"Expected exactly one blank sentinel in "+t.getName());
    Row r=t.iterator().next();check(num(r.get(key))==value,"Unexpected sentinel in "+t.getName());
    Map<String,Object> m=new LinkedHashMap<>(r);for(Column c:t.getColumns())if(c.isAutoNumber())m.remove(c.getName());return m;
  }
  static Object decode(String v){return v.charAt(0)=='N'?Integer.valueOf(v.substring(1)):new String(Base64.getDecoder().decode(v.substring(1)),StandardCharsets.UTF_8);}
  static String key(Map<String,Object> m,String t){return t.equals("tblCR")?m.get("IDMR")+":"+m.get("IDIR"):String.valueOf(m.get(t.equals("tblIR")?"IDIR":t.equals("tblMR")?"IDMR":"IDLR"));}
  public static void main(String[] args)throws Exception{
    Map<String,Map<String,Map<String,Object>>> expected=new HashMap<>();
    try(Database db=new DatabaseBuilder(new File(args[0])).open()){
      Map<String,Map<String,Object>> defaults=new HashMap<>();
      defaults.put("tblIR",blank(db.getTable("tblIR"),"IDIR",0));
      defaults.put("tblMR",blank(db.getTable("tblMR"),"IDMR",0));
      defaults.put("tblLR",blank(db.getTable("tblLR"),"IDLR",1));
      check(db.getTable("tblCR").getRowCount()==0,"Template contains children");
      check(db.getTable("tblSR").getRowCount()<=1,"Template contains sources");
      check(db.getTable("tblAR").getRowCount()==0,"Template contains addresses");
      for(String h:List.of("tblHB","tblHL"))for(Row r:db.getTable(h))check(num(r.get("IDIR"))==0&&num(r.get("IDMR"))==0,"Template contains genealogy history in "+h);
      for(String n:new String[]{"tblER","tblEX","tblNX","tblSX","tblFS","tblFX","tblGP","tblGX","tblIV","tblDM","tblRM","tblWX","tblWS"})check(db.getTable(n).getRowCount()==0,"Template contains data in "+n);
      for(String line:Files.readAllLines(Path.of(args[1]))){
        String[] a=line.split("\t",-1);String n=a[0];check(Set.of("tblIR","tblMR","tblCR","tblLR").contains(n),"Unknown table");Table t=db.getTable(n);
        Map<String,Object> m=new LinkedHashMap<>(); if(defaults.containsKey(n))m.putAll(defaults.get(n));
        else for(Column c:t.getColumns())if(!c.isAutoNumber())m.put(c.getName(),c.getType()==DataType.TEXT||c.getType()==DataType.MEMO?"":0);
        for(int i=1;i<a.length;i+=2){check(t.getColumn(a[i])!=null,"Unknown column");m.put(a[i],decode(a[i+1]));}
        // Explicit visible place ID. Jackcess supports explicit autonumbers.
        if(n.equals("tblLR")) t.setAllowAutoNumberInsert(true);
        t.addRowFromMap(m);
        Map<String,Object> wanted=new LinkedHashMap<>();for(int i=1;i<a.length;i+=2)wanted.put(a[i],decode(a[i+1]));
        expected.computeIfAbsent(n,k->new HashMap<>()).put(key(m,n),wanted);
      }
    }
    try(Database db=new DatabaseBuilder(new File(args[0])).setReadOnly(true).open()){
      for(String n:List.of("tblIR","tblMR","tblCR","tblLR")){
        Map<String,Map<String,Object>> want=expected.getOrDefault(n,new HashMap<>());
        Table t=db.getTable(n);int found=0;
        for(Row r:t){String k=key(r,n);if((n.equals("tblIR")||n.equals("tblMR"))&&k.equals("0")||n.equals("tblLR")&&k.equals("1"))continue;
          check(want.containsKey(k),"Unexpected row "+n+" "+k);found++;
          for(var e:want.get(k).entrySet()){Object v=r.get(e.getKey());Object w=e.getValue();check(w instanceof Number? v instanceof Number&&num(v)==num(w):Objects.equals(v,w),"Reopened field differs: "+n+" "+e.getKey());}
        }check(found==want.size(),"Missing rows "+n);
      }
    }
  }
}
