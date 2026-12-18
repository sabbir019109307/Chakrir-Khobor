import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2.95.0";
const APP_ORIGIN = "https://chakrir-khobor.pages.dev";
const corsHeaders = {"Access-Control-Allow-Origin":APP_ORIGIN,"Access-Control-Allow-Headers":"authorization, x-client-info, apikey, content-type","Access-Control-Allow-Methods":"POST, OPTIONS","Vary":"Origin"};
function json(data:Record<string,unknown>,status=200){return new Response(JSON.stringify(data),{status,headers:{...corsHeaders,"Content-Type":"application/json; charset=utf-8"}})}
async function sha256(value:string):Promise<string>{const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));return [...new Uint8Array(digest)].map(v=>v.toString(16).padStart(2,"0")).join("")}
Deno.serve(async(req:Request)=>{
 if(req.method==="OPTIONS")return new Response("ok",{headers:corsHeaders});
 if(req.method!=="POST")return json({error:"Method not allowed."},405);
 const origin=req.headers.get("origin");if(origin&&origin!==APP_ORIGIN)return json({error:"Origin not allowed."},403);
 let payload:Record<string,unknown>;try{const raw=await req.text();if(raw.length>8000)return json({error:"Report is too large."},413);payload=JSON.parse(raw)}catch{return json({error:"Invalid request body."},400)}
 if(typeof payload.website==="string"&&payload.website.trim())return json({ok:true},201);
 const allowedTypes=new Set(["incorrect_job","broken_link","filter_issue","account_cv","other"]);
 const reportType=typeof payload.report_type==="string"?payload.report_type:"";
 const details=typeof payload.details==="string"?payload.details.trim():"";
 const jobReference=typeof payload.job_reference==="string"?payload.job_reference.trim():"";
 const email=typeof payload.reporter_email==="string"?payload.reporter_email.trim():"";
 const pageValue=typeof payload.page_url==="string"?payload.page_url.trim():"";
 if(!allowedTypes.has(reportType))return json({error:"Choose a valid report category."},400);
 if(details.length<20||details.length>3000)return json({error:"Description must be between 20 and 3,000 characters."},400);
 if(jobReference.length>220)return json({error:"Job reference is too long."},400);
 if(email&&(email.length>254||!/^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$/i.test(email)))return json({error:"Enter a valid email address or leave it blank."},400);
 let pageUrl:URL;try{pageUrl=new URL(pageValue);if(pageUrl.origin!==APP_ORIGIN||pageUrl.protocol!=="https:")throw new Error("invalid origin");pageUrl.hash=""}catch{return json({error:"Report must reference a page on Chakrir Khobor."},400)}
 const supabaseUrl=Deno.env.get("SUPABASE_URL"),serviceKey=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
 if(!supabaseUrl||!serviceKey)return json({error:"Report service is not configured."},503);
 const rawIp=(req.headers.get("cf-connecting-ip")??req.headers.get("x-real-ip")??req.headers.get("x-forwarded-for")?.split(",")[0]?.trim()??"").trim();
 if(!rawIp)return json({error:"Could not verify the request. Please try again."},503);
 const admin=createClient(supabaseUrl,serviceKey,{auth:{persistSession:false,autoRefreshToken:false}});
 try{
  const ipHash=await sha256(rawIp),cutoff=new Date(Date.now()-60*60*1000).toISOString();
  const {count,error:countError}=await admin.from("website_reports").select("id",{count:"exact",head:true}).eq("ip_hash",ipHash).gte("created_at",cutoff);
  if(countError){console.error("Report rate-check failed:",countError.message);return json({error:"Report service is temporarily unavailable."},503)}
  if((count??0)>=5)return json({error:"এই নেটওয়ার্ক থেকে এক ঘণ্টায় সর্বোচ্চ ৫টি রিপোর্ট জমা দেওয়া যাবে। পরে আবার চেষ্টা করুন।"},429);
  const {error:insertError}=await admin.from("website_reports").insert({report_type:reportType,page_url:pageUrl.href,job_reference:jobReference||null,reporter_email:email||null,details,ip_hash:ipHash});
  if(insertError){console.error("Report insert failed:",insertError.message);return json({error:"রিপোর্ট সংরক্ষণ করা যায়নি। কিছুক্ষণ পর আবার চেষ্টা করুন।"},500)}
  return json({ok:true},201);
 }catch(error){console.error("Report handler failed:",error);return json({error:"রিপোর্ট পাঠানো যায়নি। কিছুক্ষণ পর আবার চেষ্টা করুন।"},500)}
});
