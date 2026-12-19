package cn.saig.hive28;
import android.app.*;
import android.os.*;
import android.provider.MediaStore;
import android.content.*;
import android.net.Uri;
import android.view.*;
import android.webkit.*;
import android.widget.Toast;
import java.io.*;
import java.net.*;
import org.json.JSONObject;
public class Main extends Activity {
 WebView web;
 ValueCallback<Uri[]> pending;
 Uri camera=Uri.parse("content://cn.saig.hive28.camera/capture.jpg");
 String sheet;
 public void onCreate(Bundle saved){
  super.onCreate(saved);
  web=new WebView(this);setContentView(web);
  web.setOnApplyWindowInsetsListener((v,in)->{v.setPadding(in.getSystemWindowInsetLeft(),in.getSystemWindowInsetTop(),in.getSystemWindowInsetRight(),in.getSystemWindowInsetBottom());return in.consumeSystemWindowInsets();});
  WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);
  s.setAllowContentAccess(true);s.setAllowFileAccess(false);s.setAllowFileAccessFromFileURLs(false);s.setAllowUniversalAccessFromFileURLs(false);
  web.setWebViewClient(new WebViewClient(){
   public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
   public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
    String a=req.getUrl().getScheme();
    if("http".equals(a)||"https".equals(a))return new WebResourceResponse("text/plain","utf-8",new ByteArrayInputStream(new byte[0]));
    return null;
   }
  });
  web.setWebChromeClient(new WebChromeClient(){
   public boolean onShowFileChooser(WebView v,ValueCallback<Uri[]> cb,FileChooserParams params){
    if(pending!=null)pending.onReceiveValue(null);pending=cb;
    if(params.isCaptureEnabled()){
     Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
     i.putExtra(MediaStore.EXTRA_OUTPUT,camera);i.setClipData(ClipData.newRawUri("capture",camera));
     i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION|Intent.FLAG_GRANT_READ_URI_PERMISSION);
     try{startActivityForResult(i,10);return true;}catch(ActivityNotFoundException ex){notice("相机不可用，请从相册选择");}
    }
    Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
    i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,params.getMode()==FileChooserParams.MODE_OPEN_MULTIPLE);
    try{startActivityForResult(i,11);}catch(Exception e){pending.onReceiveValue(null);pending=null;notice("无法打开文件选择器");}
    return true;
   }
  });
  web.addJavascriptInterface(new Bridge(),"Hive");
  web.loadUrl("file:///android_asset/index.html");
 }
 void notice(String t){Toast.makeText(this,t,Toast.LENGTH_LONG).show();}
 protected void onActivityResult(int request,int result,Intent data){
  super.onActivityResult(request,result,data);
  if(request==12){
   if(result==RESULT_OK&&data!=null)try(OutputStream out=getContentResolver().openOutputStream(data.getData())){out.write(sheet.getBytes("UTF-8"));notice("进度表已保存");}catch(Exception e){notice("保存失败");}
   sheet=null;return;
  }
  if(pending==null)return;
  Uri[] a=null;
  if(result==RESULT_OK){
   if(request==10)a=new Uri[]{camera};
   else if(data!=null&&data.getClipData()!=null){
    ClipData clip=data.getClipData();a=new Uri[clip.getItemCount()];
    for(int n=0;n<a.length;n++)a[n]=clip.getItemAt(n).getUri();
   }else if(data!=null&&data.getData()!=null)a=new Uri[]{data.getData()};
  }
  pending.onReceiveValue(a);pending=null;
 }
 public class Bridge {
  @JavascriptInterface public void saveCSV(String name,String content){
   sheet=content;
   runOnUiThread(()->{try{startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/csv").putExtra(Intent.EXTRA_TITLE,"内部进度表.csv"),12);}catch(Exception e){notice("无法打开保存窗口");}});
  }
  @JavascriptInterface public void sync(String ip,String key,String body){
   new Thread(()->{
    String result="";
    try{
     if(!ip.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")||!InetAddress.getByName(ip).isSiteLocalAddress()||!key.matches("[0-9]{10}"))throw new IOException();
     HttpURLConnection h=(HttpURLConnection)new URL("http://"+ip+":18228/api/28").openConnection(Proxy.NO_PROXY);
     h.setInstanceFollowRedirects(false);h.setRequestProperty("X-Project",key);h.setConnectTimeout(6000);h.setReadTimeout(18000);
     if(!body.isEmpty()){h.setRequestMethod("POST");h.setDoOutput(true);try(OutputStream out=h.getOutputStream()){out.write(body.getBytes("UTF-8"));}}
     try(BufferedReader input=new BufferedReader(new InputStreamReader(h.getResponseCode()==200?h.getInputStream():h.getErrorStream(),"UTF-8"))){
      StringBuilder sb=new StringBuilder();String line;while((line=input.readLine())!=null)sb.append(line);result=sb.toString();
     }finally{h.disconnect();}
    }catch(Exception e){}
    String js="window.hiveResult("+JSONObject.quote(result)+")";
    runOnUiThread(()->web.evaluateJavascript(js,null));
   }).start();
  }
 }
 public void onBackPressed(){web.evaluateJavascript("(()=>{const d=document.querySelector('dialog[open]');if(d){d.close();return true}return false})()",v->{if(!"true".equals(v))finish();});}
}