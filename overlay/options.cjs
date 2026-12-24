const { parseArgs } = require('node:util');

function parseOptions(args) {
  const logging = args.filter(arg => arg === '--log' || arg.startsWith('--log='));
  if (logging.length > 1 || logging.some(arg => !['--log', '--log=failed'].includes(arg))) {
    throw new Error('Specify at most one logging option: --log or --log=failed.');
  }
  const { values } = parseArgs({
    args: args.map(arg => arg === '--log=failed' ? '--log' : arg),
    options: {
      help: { type: 'boolean', short: 'h' },
      game: { type: 'string' },
      'full-client': { type: 'boolean' },
      indices: { type: 'boolean' },
      'test-target': { type: 'string' },
      'no-status': { type: 'boolean' },
      'no-boundaries': { type: 'boolean' },
      gameplay: { type: 'boolean' },
      'shadow-native': { type: 'boolean' },
      ost: { type: 'boolean' },
      'ost-terminal': { type: 'boolean' },
      specimens: { type: 'boolean' },
      ocr: { type: 'boolean' },
      'hybrid-ocr': { type: 'boolean' },
      yomitan: { type: 'boolean' },
      'mouse-lookup': { type: 'boolean' },
      'yomitan-settings': { type: 'boolean' },
      'import-dictionary': { type: 'string' },
      'official-english': { type: 'boolean' },
      'rewrite-policy': { type: 'string' },
      'official-index': { type: 'string' },
      'subtitle-position': { type: 'string' },
      log: { type: 'boolean' },
    },
  });
  if (values.ost && values['ost-terminal']) throw new Error('Choose --ost or --ost-terminal.');
  if (values.game !== undefined && !['sen3', 'rewrite'].includes(values.game)) {
    throw new Error('Use --game sen3 (default) or --game rewrite.');
  }
  if (values['rewrite-policy'] !== undefined &&
      (values.game !== 'rewrite' || !values['official-english'] ||
       !['strict', 'record-candidate'].includes(values['rewrite-policy']) ||
       args.filter(arg => arg === '--rewrite-policy' || arg.startsWith('--rewrite-policy=')).length !== 1)) {
    throw new Error('Use --rewrite-policy strict or record-candidate once with --game rewrite --official-english.');
  }
  if (values.game === 'rewrite' && !values.help) {
    if (values.ost) throw new Error('Rewrite+ supports terminal music announcements only. Use --ost-terminal.');
    if (!(values.yomitan || values['official-english']) || !values['full-client'] || (!values.indices && !values.gameplay)) {
      throw new Error('Use --game rewrite --full-client with --yomitan or --official-english and --indices or --gameplay.');
    }
    if (values['official-english']) values['rewrite-policy'] ??= 'strict';
    for (const option of ['mouse-lookup', 'test-target', 'shadow-native', 'specimens', 'ocr', 'hybrid-ocr',
      'official-index', 'subtitle-position']) {
      if (values[option] !== undefined) throw new Error(`--${option} is for CS3. Rewrite+ uses the normal game cursor.`);
    }
  }
  if (values.gameplay && (!values['full-client'] || values.indices || values['yomitan-settings'])) {
    throw new Error('Use --gameplay with --full-client. Launch separately for indices or Yomitan settings.');
  }
  if (values.yomitan && (!values['full-client'] || values['yomitan-settings'])) {
    throw new Error('Use --yomitan with --full-client, or open --yomitan-settings separately.');
  }
  const target = values['test-target'];
  if (target !== undefined && !['p-prefix', 'prefix-composition'].includes(target)) {
    throw new Error('Use --test-target p-prefix or --test-target prefix-composition.');
  }
  if (target && !values.help && (!values.indices || !values.yomitan ||
      values['no-status'] || values['no-boundaries'])) {
    throw new Error(`--test-target ${target} requires --full-client --indices --yomitan with status and borders enabled.`);
  }
  if (values['mouse-lookup'] && !values.yomitan) {
    throw new Error('--mouse-lookup requires --full-client --yomitan and 1920×1080 borderless CS3.');
  }
  if (values['import-dictionary'] !== undefined && !values['yomitan-settings']) {
    throw new Error('--import-dictionary requires --yomitan-settings.');
  }
  if (values['official-english'] && (!values['full-client'] || values['yomitan-settings'])) {
    throw new Error('Use --official-english with --full-client, separately from Yomitan settings.');
  }
  if (!values['official-english'] &&
      (values['official-index'] !== undefined || values['subtitle-position'] !== undefined)) {
    throw new Error('--official-index and --subtitle-position require --official-english.');
  }
  if (values['subtitle-position'] !== undefined && !['auto', 'top', 'bottom'].includes(values['subtitle-position'])) {
    throw new Error('Use --subtitle-position auto, top or bottom.');
  }
  if (values['hybrid-ocr']) values.ocr = true;
  if (values.ocr && (!values['full-client'] || !(values.yomitan || values.specimens) || values['yomitan-settings'])) {
    throw new Error('Use --ocr with --full-client and --yomitan or --specimens.');
  }
  return { ...values, log: values.log ? (logging[0] === '--log=failed' ? 'failed' : 'full') : undefined };
}

module.exports = { parseOptions };
