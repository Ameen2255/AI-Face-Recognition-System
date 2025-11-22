# FACE RECOGNITION DIAGNOSTIC ANALYSIS

## PROBLEM: Student Details Not Showing on Camera

**Symptoms:**
- Face detection box appears (camera sees face)
- But student name/details never appear in recognition panel
- Status shows "Unknown" or "Face not enrolled"

## POSSIBLE ROOT CAUSES

### 1. **Face Bank is Empty** (Most Likely)
- **Check:** Visit `http://localhost:5000/live/debug/face_bank`
- **If empty:** No students have face data stored
- **Solution:** Add face samples via Admin → Student → Live Camera → Capture Snapshot

### 2. **Face Encodings Not Stored Correctly**
- **Check:** Look at Flask terminal when capturing snapshots
- **Look for:** "Face bank refreshed" messages with student counts
- **If missing:** Encoding computation might be failing silently

### 3. **Recognition Threshold Too Strict**
- **Current:** 0.60 distance threshold
- **Check:** Flask logs show distance values > 0.60
- **Solution:** Distance might be 0.61-0.70 (close but rejected)

### 4. **Face Bank Not Refreshing**
- **Check:** Flask terminal should show "Face bank refreshed" every 5 seconds
- **If not:** Cache might be stuck

### 5. **Encoding Quality Mismatch**
- **Problem:** Upload uses full resolution, recognition uses 0.75x downscale
- **Result:** Encodings computed differently, causing high distances

### 6. **JavaScript Not Updating**
- **Check:** Browser console for errors
- **Check:** Network tab shows `/live/status` returning data
- **If failing:** Status endpoint might not be updating `live_state`

## DIAGNOSTIC STEPS

### Step 1: Check Face Bank Status
```
Visit: http://localhost:5000/live/debug/face_bank
Expected: JSON showing students with encoding counts
If empty: No face data exists - need to add samples
```

### Step 2: Check Flask Logs
```
Look for:
- "Face bank refreshed: X students, Y total face records"
- "Match: [Name] (distance=0.XX)"
- "Match rejected: distance=0.XX but margin too small"
- "Face bank is empty - no students have face data"
```

### Step 3: Test Face Detection
```
- Stand in front of camera
- Face box should appear (red or green)
- Check Flask logs for distance calculations
```

### Step 4: Verify Face Data Storage
```
1. Go to Admin → Students → [Student] → Live Camera
2. Capture 3-5 snapshots
3. Check Flask terminal for "Face bank refreshed" message
4. Visit /live/debug/face_bank to verify student appears
```

## MOST COMMON ISSUE

**90% of cases:** Face bank is empty or face encodings aren't being stored.

**Quick Fix:**
1. Go to Admin panel
2. Select a student
3. Click "Live Camera"
4. Capture 5-10 snapshots (different angles)
5. Wait 5 seconds
6. Refresh `/live` page
7. Stand in front of camera

## DETAILED FIX CHECKLIST

- [ ] Verify face bank has students: `/live/debug/face_bank`
- [ ] Check Flask logs show "Face bank refreshed" with student count > 0
- [ ] Capture multiple snapshots per student (5+ recommended)
- [ ] Wait 5 seconds after capturing for cache refresh
- [ ] Check Flask logs during recognition for distance values
- [ ] Verify distance < 0.60 for successful match
- [ ] Check browser console for JavaScript errors
- [ ] Verify `/live/status` endpoint returns student data
- [ ] Test with actual person (not photo) for best results

