package cn.saig.hive28;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import java.io.*;
public class Capture extends ContentProvider {
 public boolean onCreate(){return true;}
 public String getType(Uri u){return "image/jpeg";}
 public Cursor query(Uri u,String[] a,String b,String[] c,String d){
  MatrixCursor m=new MatrixCursor(new String[]{"_display_name","_size"});
  m.addRow(new Object[]{"capture.jpg",new File(getContext().getCacheDir(),"capture.jpg").length()});return m;
 }
 public ParcelFileDescriptor openFile(Uri u,String mode)throws FileNotFoundException{
  if(!"/capture.jpg".equals(u.getPath()))throw new FileNotFoundException();
  int flags=ParcelFileDescriptor.parseMode(mode);
  if(mode.contains("w"))flags|=ParcelFileDescriptor.MODE_CREATE;
  return ParcelFileDescriptor.open(new File(getContext().getCacheDir(),"capture.jpg"),flags);
 }
 public int delete(Uri u,String a,String[] b){return 0;}
 public Uri insert(Uri u,ContentValues c){return null;}
 public int update(Uri u,ContentValues v,String a,String[] b){return 0;}
}