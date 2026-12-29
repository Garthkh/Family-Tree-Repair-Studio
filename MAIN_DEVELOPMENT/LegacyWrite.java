import java.io.File;
import java.nio.file.*;
import com.healthmarketscience.jackcess.*;
class LegacyWrite {
  public static void main(String[] args) throws Exception {
    try (Database db = new DatabaseBuilder(new File(args[0])).open()) {
      for (String line : Files.readAllLines(Path.of(args[1]))) {
        String[] a=line.split("\t",-1);
        Table t=db.getTable(a[1]); Cursor c=t.getDefaultCursor();
        if (!c.findFirstRow(t.getColumn(a[2]), Integer.valueOf(a[3]))) throw new Exception("Missing row: "+a[1]+" "+a[3]);
        if (a[0].equals("D")) c.deleteCurrentRow();
        else if (a[0].equals("U")) {
          Column col=t.getColumn(a[4]);
          Object value=a[5].equals("N") ? (Object)Integer.valueOf(a[6]) : a[6];
          c.setCurrentRowValue(col,value);
        } else throw new Exception("Unknown operation");
      }
    }
    try (Database db=new DatabaseBuilder(new File(args[0])).setReadOnly(true).open()) {
      if (db.getTable("tblIR")==null) throw new Exception("Reopen failed");
    }
  }
}
