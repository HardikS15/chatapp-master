const fs = require('fs');
let html = fs.readFileSync('/home/chatapp/public_html/web/chat.html', 'utf8');

// 1. Find the disappearing messages modal start
const startIdx = html.indexOf('<!-- Disappearing Messages Modal -->');
if (startIdx === -1) { console.log('Could not find start index'); process.exit(1); }

// 2. Find the end of all modals (before script tag)
const endIdx = html.indexOf('<script src="chat.js"></script>');
if (endIdx === -1) { console.log('Could not find end index'); process.exit(1); }

let modals = html.substring(startIdx, endIdx);
let rest = html.substring(0, startIdx);
let after = html.substring(endIdx);

// 3. Close the chat-app div in 'rest'
// We know from grep that line 13 starts it and it's currently unclosed until far down.
// We'll add a </div> right before where we cut out the modals.
rest = rest.trim() + '\n</div> <!-- end chat-app -->\n\n';

fs.writeFileSync('/home/chatapp/public_html/web/chat.html', rest + modals + after);
console.log('HTML restructured successfully');
