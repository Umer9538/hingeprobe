import 'package:flutter/material.dart';

/// A text field above a long list. The controller and the scroll position
/// live in this State object, so they last exactly as long as the State does.
class FormPage extends StatefulWidget {
  const FormPage({super.key});

  @override
  State<FormPage> createState() => _FormPageState();
}

class _FormPageState extends State<FormPage> {
  final TextEditingController _text = TextEditingController();
  final ScrollController _scroll = ScrollController();

  @override
  void dispose() {
    _text.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Subject form')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: TextField(
              controller: _text,
              decoration: const InputDecoration(
                border: OutlineInputBorder(),
                labelText: 'Note',
              ),
            ),
          ),
          Expanded(
            child: ListView.builder(
              controller: _scroll,
              itemCount: 200,
              itemBuilder: (context, i) => ListTile(title: Text('Row $i')),
            ),
          ),
        ],
      ),
    );
  }
}
